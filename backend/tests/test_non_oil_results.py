import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import MagicMock, patch
from zipfile import ZipFile

import app
import non_oil_results as results
import non_oil_report_presentation as renderer
from tests import test_non_oil_report_presentation as fixtures


def sample(number, station, description, region='浦东片区', standard=5018):
    return dict(id=number, station_id=station, station_name=f'测试站{station}', region=region,
                description=description, standard_id=standard, table_name=app.NON_OIL_REPORT_ONSITE_TABLE,
                standard_detail_text='检查项目：商品订单、入库、盘点等情况')


def issue(number, station, project, description='', group=False):
    return dict(issue_id=number, station_id=station, source_project=project, description=description,
                table_name=app.NON_OIL_REPORT_GROUP_PURCHASE_TABLE if group else app.NON_OIL_REPORT_ONSITE_TABLE,
                category_name='其他')


class NonOilResultsTest(unittest.TestCase):
    def test_inventory_both_positive_and_contradictory_evidence(self):
        for text in ('非问题', '非问题项', '没问题', '没有问题', '无盘盈盘亏', '未发现差异',
                     '该站抽盘无问题', '非油抽盘准确率100％，未见非油月度手工盘点表'):
            self.assertIs(results.inventory_verdict(text), True, text)
        for text in ('非问题项，实际盘亏一件', '有问题', '抽盘准确率未达到100%', '账实不一致，其余商品账实一致',
                     '并非问题', '准确率95%，其余无问题'):
            self.assertIs(results.inventory_verdict(text), False, text)
        self.assertIsNone(results.inventory_summary([])['percentage'])

    def test_5018_station_dedup_and_verified_quotes(self):
        observations = results.inventory_evidence([
            sample(1, 1, '非问题'), sample(2, 1, '没有问题'), sample(3, 2, '非问题'),
            sample(4, 2, '盘亏'), sample(5, 3, '所查商品数量全部相同', '中油同盛', '5018'),
            sample(6, 4, '已盘点', '中油同盛'), sample(7, 5, '非问题项', standard=5019),
        ])
        summary = results.inventory_summary(observations, [
            {'ref': 4, 'quote': '盘亏'}, {'ref': '5', 'quote': '数量全部相同'},
            {'ref': 6, 'quote': '全部一致'},
        ])
        self.assertEqual((summary['total'], summary['count'], summary['percentage']), (4, 2, 50))
        self.assertEqual({r['region']: r['percentage'] for r in summary['regions']},
                         {'中油同盛': 50, '浦东片区': 50})
        self.assertEqual([s['station_id'] for s in summary['stations'] if s['accurate']], [1, 3])
        self.assertEqual(summary['stations'][2]['records'][0]['source'], 'ai')

    def test_selected_issues_only_in_metrics_and_ai_citations(self):
        rows = [issue(n, 1, '店销商品摆放情况', '价签缺失') for n in range(1, 5)]
        rows.extend([issue(5, 1, '商品订单、入库、盘点等情况', '盘亏'),
                     issue(6, 2, '仓库管理情况', '仓库分区'), issue(7, 2, '团购业务', '团购审批', True)])
        report = dict(summary=dict(station_count=3), units=[
            dict(unit_name=name, station_count=1, issue_count=n, average_issue_count=n, unit_type='region')
            for name, n in [('甲', 2), ('乙', 3), ('丙', 3)]])
        metrics = results.result_metrics(report, rows)
        self.assertEqual([r['count'] for r in metrics['roots']], [4, 1, 1, 1])
        self.assertEqual(metrics['combined_share'], 71.4)
        self.assertEqual(metrics['frequent_share'], 33.3)
        self.assertEqual(metrics['overlaps'][0]['count'], 1)
        self.assertEqual([u['rank'] for u in metrics['ranking']], [1, 1, 3])
        results.apply_analysis(metrics, dict(
            cause_examples=[dict(name=results.CAUSES[0], issue_ids=[1], content='价签缺失'),
                            dict(name=results.CAUSES[0], issue_ids=[6], content='错误跨组引用')],
            attribution_analysis=[dict(title='虚构', content='引用不存在', issue_ids=[1234]),
                                  dict(title='统计', content='占比99%', issue_ids=[1]),
                                  dict(title='盘点', content='核对库存', issue_ids=[5])]))
        self.assertEqual(metrics['roots'][0]['examples'], '价签缺失')
        self.assertEqual([r['title'] for r in metrics['relations']], ['盘点'])

    def test_job_excluded_non_issue_still_counts_as_inventory_not_defect(self):
        with ExitStack() as stack:
            mocked = {}
            for name, value in {
                'get_db_connection': MagicMock(), 'get_user_by_id': {'id': 1}, 'has_permission': True,
                'update_inspection_report_job': None, 'resolve_inspection_report_source_selection': ({}, {}),
                'get_non_oil_report_excluded_issue_ids': {1}, 'get_non_oil_report_classification_map': {},
                'get_non_oil_key_issue_classification_map': {}, 'append_inspection_table_scope_filter': False,
                'append_station_region_scope_filter': False, 'read_non_oil_rules': {}, 'match_non_oil_rules': set(),
                'fetch_non_oil_report_issue_rows': [sample(1, 1, '非问题项')],
                'build_non_oil_template_presentation': {'slide_count': 0},
                'save_inspection_report_snapshot': None, 'generate_non_oil_report_insights': None,
            }.items():
                mocked[name] = stack.enter_context(patch.object(app, name, return_value=value))
            app.generate_non_oil_report_job('test-inventory', 1, '2026-11', 'scope')
        saved = mocked['save_inspection_report_snapshot'].call_args.args[4]
        self.assertEqual(saved['inventory_comparison']['count'], 1)
        self.assertEqual(saved['summary']['total_issue_count'], 0)
        self.assertEqual(sum(r['count'] for r in saved['result_metrics']['roots']), 0)
        mocked['generate_non_oil_report_insights'].assert_not_called()

    def test_export_inserts_editable_paginated_inventory_before_section_four(self):
        report = fixtures.NonOilReportPresentationTest().make_report()
        report['summary'].update(station_count=2, region_count=1, holding_unit_count=0, average_issue_count=2.5)
        report['month_label'] = '2026年7月'
        report['result_metrics'] = results.result_metrics(report, [
            issue(n, 1, '店销商品摆放情况', '价签缺失') for n in range(5)])
        results.apply_analysis(report['result_metrics'], {})
        observations = results.inventory_evidence([sample(i, i, '非问题') for i in range(30)])
        report['inventory_comparison'] = results.inventory_summary(observations)
        with tempfile.TemporaryDirectory() as root, patch.object(renderer, '_render_presentation_preview', return_value=[]):
            path = Path(root) / 'report.pptx'
            renderer.build_non_oil_template_presentation(report, root, path)
            with ZipFile(path) as deck:
                self.assertEqual(len(set(deck.namelist())), len(deck.namelist()))
            slides = renderer.Presentation(path).slides
            texts = [''.join(s._element.xpath('.//a:t/text()')) for s in slides]
            pages = [i for i, text in enumerate(texts) if '抽盘准确100%站点名单' in text]
            self.assertEqual(len(pages), 3)
            self.assertIn('04PART具体结果分析', texts[pages[-1] + 1])
            names = []
            for idx in pages:
                tables = [s.table for s in slides[idx].shapes if s.has_table]
                self.assertEqual(len(tables), 2)
                names.extend(r.cells[1].text.strip() for r in list(tables[1].rows)[1:])
            self.assertCountEqual(names, [row['station_name'] for row in observations])
            self.assertIn('三大核心发现', texts[-3])
            self.assertIn('问题关联性分析', texts[-2])
            self.assertNotIn('AI生成内容', ''.join(texts[-3:]))
