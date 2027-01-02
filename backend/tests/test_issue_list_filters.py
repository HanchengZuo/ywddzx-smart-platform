import json
import os
import unittest
from contextlib import ExitStack
from unittest.mock import MagicMock, patch
from werkzeug.datastructures import MultiDict

import app as api
from app import append_issue_list_filter_clauses, normalize_issue_list_filters
from issue_description_filter import (
    IssueDescriptionFilterError, description_filter_clause, parse_description_keywords,
)


class IssueListFilterTests(unittest.TestCase):
    def test_issue_cards_prefer_recorded_codes_and_their_own_snapshot(self):
        row = {'standard_id': 100, **api.internal_reference_snapshot([
            {'internal_standard_id': 'CS1', 'content': '第一条\n附加说明'},
            {'internal_standard_id': 'CS2', 'content': '第二条'},
        ])}
        cards = api.issue_standard_cards(row, {'CS1': {'code': 'CS1', 'tags': [1], 'content': '新内容'}},
                                         {100: [{'code': 'CS3'}]})
        self.assertEqual([(c['code'], c['content'], c['tags']) for c in cards],
                         [('CS1', '第一条\n附加说明', [1]), ('CS2', '第二条', [])])
        self.assertEqual(api.issue_standard_cards({}, {}, {}), [])

    def test_report_snapshot_fallback_uses_disabled_ids_once_without_writing_back(self):
        cur = MagicMock()
        cur.fetchall.return_value = [
            {'standard_id': 12, 'standard_detail_text':'历史内容'},
            {'standard_id': 13, 'standard_detail_text':None},
            {'standard_id': 13, 'standard_detail_text':' '},
        ]
        with patch.object(api, 'fetch_external_standard_map', return_value={
            13: {'is_active':False, 'standard_detail_text':'历史规范'}
        }) as lookup:
            rows = api.report_issue_rows(cur)
        lookup.assert_called_once_with(cur, {13})
        self.assertEqual([r['standard_detail_text'] for r in rows], ['历史内容','历史规范','历史规范'])
        cur.execute.assert_not_called()

    def test_month_becomes_an_inclusive_calendar_range(self):
        filters = normalize_issue_list_filters(
            {
                "month": "2026-09",
                "date_from": "2020-01-01",
                "date_to": "2020-01-02",
            }
        )

        self.assertEqual(filters["date_from"], "2026-09-01")
        self.assertEqual(filters["date_to"], "2026-09-30")

    def test_multi_select_and_camel_case_values_are_normalized(self):
        filters = normalize_issue_list_filters(
            {
                "regions": '["浦东", "松金", "浦东"]',
                "inspectionTableName": ["计量稽查检查表（现场）"],
                "standardTags": '["区域：卸油区"]',
                "issueDescription": "铅封",
            }
        )

        self.assertEqual(filters["regions"], ["浦东", "松金"])
        self.assertEqual(filters["inspection_tables"], ["计量稽查检查表（现场）"])
        self.assertEqual(filters["standard_tags"], ["区域：卸油区"])
        self.assertEqual(filters["issue_description"], "铅封")

    def test_filters_build_server_side_date_and_status_conditions(self):
        filters = normalize_issue_list_filters(
            {
                "date_from": "2026-09-01",
                "date_to": "2026-09-04",
                "status": "待签名",
            }
        )
        clauses = []
        params = []

        append_issue_list_filter_clauses(clauses, params, filters)

        sql_text = " ".join(clauses)
        self.assertIn("i.created_at >= %s::date", sql_text)
        self.assertIn("i.created_at < (%s::date + INTERVAL '1 day')", sql_text)
        self.assertIn("i.status = '待整改'", sql_text)
        self.assertIn("COALESCE(i.audit_status, 'pending') = 'approved'", sql_text)
        self.assertEqual(params[:2], ["2026-09-01", "2026-09-04"])

    def test_closed_status_keeps_legacy_status_aliases_visible(self):
        filters = normalize_issue_list_filters({"status": "已闭环"})
        clauses = []
        params = []

        append_issue_list_filter_clauses(clauses, params, filters)

        self.assertIn("i.status = ANY(%s)", " ".join(clauses))
        self.assertEqual(params[-1], ["已闭环", "已整改"])

    def test_status_and_review_result_accept_old_and_new_filter_formats(self):
        for source in (
            {"status": ["待整改", "待复核"], "reviewResult": ["整改不通过", "整改通过"]},
            MultiDict([("status", "待整改"), ("status", "待复核"), ("status", "待整改"),
                       ("review_result", '["整改不通过","整改通过"]')]),
        ):
            filters = normalize_issue_list_filters(source)
            self.assertEqual(filters["status"], ["待整改", "待复核"])
            self.assertEqual(filters["review_result"], ["整改不通过", "整改通过"])
        self.assertEqual(normalize_issue_list_filters({"status": "待整改"})["status"], ["待整改"])
        self.assertEqual(normalize_issue_list_filters({"review_result": "整改通过"})["review_result"], ["整改通过"])
        self.assertEqual(normalize_issue_list_filters({"status": "[]"})["status"], [])

    def test_keyword_separators_deduplication_and_empty_input(self):
        self.assertEqual(parse_description_keywords(' 接地,锈蚀，接地;破损；损坏、ETC\nEtc\t油品 '),
                         ['接地', '锈蚀', '破损', '损坏', 'ETC', '油品'])
        self.assertEqual(description_filter_clause(' ,，；、 '), ('', []))
        self.assertEqual(description_filter_clause('铅封')[1], ['%铅封%'])

    def test_get_and_export_json_preserve_commas_and_match_mode(self):
        for source in (MultiDict({'issue_description': '接地,锈蚀', 'description_match': 'any'}),
                       {'issueDescription': '接地,锈蚀', 'descriptionMatch': 'any'}):
            filters = normalize_issue_list_filters(source)
            self.assertEqual(filters['issue_description'], '接地,锈蚀')
            clauses, params = [], []
            append_issue_list_filter_clauses(clauses, params, filters)
            self.assertIn(' OR ', clauses[0])
            self.assertTrue(clauses[0].startswith('(') and clauses[0].endswith(')'))
            self.assertEqual(params, ['%接地%', '%锈蚀%'])

    def test_and_mode_and_literal_wildcards_are_bound_parameters(self):
        clause, params = description_filter_clause("50% A_B C!D 'OR")
        self.assertEqual(clause.count(' AND '), 3)
        self.assertNotIn('50%', clause)
        self.assertNotIn("'OR", clause)
        self.assertEqual(params, ['%50!%%', '%A!_B%', '%C!!D%', "%'OR%"])

    def test_limits_and_invalid_mode_rejected_without_silent_truncation(self):
        self.assertEqual(len(parse_description_keywords(' '.join(f'词{i}' for i in range(20)))), 20)
        for value in ('词' * 1001, '😀' * 1001, ' '.join(f'词{i}' for i in range(21))):
            with self.assertRaises(IssueDescriptionFilterError):
                normalize_issue_list_filters({'issue_description': value})
        with self.assertRaises(IssueDescriptionFilterError):
            normalize_issue_list_filters({'description_match': 'any) OR TRUE --'})

    def test_any_mode_keeps_visibility_and_other_filters_outside_or_group(self):
        cur = MagicMock()
        with patch.object(api, 'build_issue_list_visibility_scope', return_value=(['i.station_id = %s'], [7])), \
             patch.object(api, 'should_hide_inspector_contact_info', return_value=False):
            source = {'issue_description': '接地 锈蚀', 'description_match': 'any', 'regions': ['浦东']}
            _, where, params, _ = api.build_issue_list_query_context(cur, {'id': 1}, source)
            self.assertTrue(where.startswith('WHERE i.station_id = %s AND s.region = ANY(%s) AND ('))
            self.assertEqual(params, [7, ['浦东'], '%接地%', '%锈蚀%'])
            cur.fetchall.return_value = [{'id': 2}, {'id': 1}]
            self.assertEqual(api.fetch_issue_list_ids(cur, {'id': 1}, source), [2, 1])
            query, export_params = cur.execute.call_args.args
            self.assertIn(where, str(query))
            self.assertEqual(export_params, params)

    def test_invalid_description_returns_actionable_400(self):
        conn = MagicMock()
        conn.cursor.return_value.fetchone.return_value = {'id': 1, 'role': 'root'}
        with ExitStack() as stack:
            stack.enter_context(api.app.test_request_context('/api/issues', query_string={'user_id': 1, 'issue_description': '词' * 1001}))
            stack.enter_context(patch.object(api, 'get_db_connection', return_value=conn))
            for name in ('ensure_issue_inspector_schema', 'ensure_inspection_completion_schema', 'auto_complete_overdue_inspections',
                         'can_edit_inspection_issues', 'can_delete_inspection_issues', 'can_audit_inspection_issues', 'can_change_issue_inspector'):
                stack.enter_context(patch.object(api, name))
            response, status = api.get_issues()
            self.assertEqual(status, 400)
            self.assertIn('1000', response.get_json()['error'])

    def test_export_summary_retains_description_and_mode_label(self):
        summary = {'issueDescription': '任一包含：接地、锈蚀'}
        self.assertEqual(api.normalize_issue_export_filter_summary(summary), summary)

    def test_pending_display_and_audit_permission_follow_record_confirmation(self):
        for completion, expected, can_audit in (
            (None, '待确认', False),
            (api.INSPECTION_COMPLETION_PENDING, '待确认', False),
            (api.INSPECTION_COMPLETION_DONE, '待审核', True),
        ):
            with self.subTest(completion=completion):
                issue = api.normalize_issue_row_for_response(
                    dict(status='待整改', audit_status='pending', inspection_completion_status=completion),
                    user={'id': 1, 'role': 'root'}, can_explicit_audit=True,
                )
                self.assertEqual(issue['status'], expected)
                self.assertEqual(issue['raw_status'], '待整改')
                self.assertEqual(issue['can_audit_issue'], can_audit)

    @unittest.skipUnless(os.environ.get('ISSUE_LIFECYCLE_DB_TEST') == '1', 'local PostgreSQL; temporary table only')
    def test_postgres_literal_matches_scope_count_and_pagination(self):
        conn = api.get_db_connection()
        try:
            cur = conn.cursor()
            cur.execute('CREATE TEMP TABLE issues(id int, station_id int, description text)')
            rows = [(1, 1, '接地线锈蚀'), (2, 1, '接地损坏'), (3, 1, '锈蚀的接地线'),
                    (4, 2, '锈蚀'), (5, 1, '50% A_B C!D'), (6, 1, '500 A0B CDD'), (7, 1, None)]
            cur.executemany('INSERT INTO issues VALUES(%s,%s,%s)', rows)
            for mode, expected in [('all', [1, 3]), ('any', [1, 2, 3])]:
                clause, params = description_filter_clause('接地,锈蚀', mode)
                where = 'i.station_id = %s AND ' + clause
                cur.execute('SELECT count(*) AS n FROM issues i WHERE ' + where, [1, *params])
                self.assertEqual(cur.fetchone()['n'], len(expected))
                for offset, expected_id in enumerate(expected):
                    cur.execute('SELECT id FROM issues i WHERE ' + where + ' ORDER BY id LIMIT 1 OFFSET %s', [1, *params, offset])
                    self.assertEqual(cur.fetchone()['id'], expected_id)
            for text in ('50%', 'A_B', 'C!D'):
                clause, params = description_filter_clause(text)
                cur.execute('SELECT id FROM issues i WHERE ' + clause, params)
                self.assertEqual([row['id'] for row in cur.fetchall()], [5])
        finally:
            conn.rollback()
            conn.close()


@unittest.skipUnless(os.environ.get('ISSUE_LIFECYCLE_DB_TEST') == '1', 'local PostgreSQL; temporary tables only')
class IssueListStatusDatabaseTests(unittest.TestCase):
    def setUp(self):
        self.conn = api.get_db_connection()
        self.addCleanup(self.conn.close)
        self.cur = self.conn.cursor()
        self.addCleanup(self.cur.close)
        self.cur.execute("""
            CREATE TEMP TABLE users (id int PRIMARY KEY, role text, station_id int, real_name text, phone text);
            CREATE TEMP TABLE stations (id int PRIMARY KEY, region text, station_name text,
                station_manager_name text, station_manager_phone text);
            CREATE TEMP TABLE inspection_tables (id int PRIMARY KEY, table_name text, checklist_mode text DEFAULT 'offline');
            CREATE TEMP TABLE inspection_issue_appeals (id int PRIMARY KEY, issue_id int, status text, updated_at timestamptz);
            CREATE TEMP TABLE inspection_inspector_confirmations(inspection_id int, inspector_id int, confirmed_at timestamp);
            CREATE TEMP TABLE inspections (id int PRIMARY KEY, inspector_id int, inspector_completion_status text,
                sign_status text, station_manager_signed_name text, station_manager_signed_at timestamp,
                station_manager_signature_path text);
            CREATE TEMP TABLE issues (id int PRIMARY KEY, inspection_id int, station_id int DEFAULT 1,
                inspection_table_id int DEFAULT 1, inspector_id int, submitted_by int, created_at timestamp DEFAULT CURRENT_TIMESTAMP,
                status text DEFAULT '待整改', audit_status text, audited_by int, audited_at timestamp, audit_source text,
                auto_audit_rule_id int, auto_audit_rule_name text, auto_audit_match_summary text, is_excellent boolean,
                standard_id int, standard_detail_text text, internal_standard_id text, internal_standard_detail_text text,
                description text, photo_path text, rectification_result text, rectification_note text,
                rectification_at timestamp, rectification_photo_path text, review_result text, review_note text,
                review_at timestamp, review_photo_path text, non_oil_review_stage text, quality_review_handoff_id int);
            INSERT INTO users VALUES (1, 'root', NULL, '测试审核人', NULL);
            INSERT INTO stations VALUES (1, '测试片区', '测试站', '测试负责人', NULL);
            INSERT INTO inspection_tables VALUES (1, '测试检查表');
            INSERT INTO inspections (id, inspector_id, inspector_completion_status, sign_status)
            VALUES (1, 1, '待检查人确认', '待签名确认'), (2, 1, '已确认完成', '待签名确认'),
                   (3, 1, NULL, '待签名确认'), (4, 1, '已确认完成', '已签名确认');
            INSERT INTO issues (id, inspection_id, audit_status, status)
            VALUES (11,1,'pending','待整改'), (12,2,'pending','待整改'), (13,3,NULL,'待整改'),
                   (14,2,'approved','待整改'), (15,2,'rejected','待整改'), (16,4,'approved','待整改'),
                   (17,4,'approved','已整改'), (18,4,'approved','站经无法整改');
            UPDATE issues SET review_result = CASE id WHEN 16 THEN '整改未通过' WHEN 17 THEN '已整改'
                WHEN 18 THEN '通过站级无法整改' END WHERE id IN (16, 17, 18);
        """)
        self.actor = {'id': 1, 'role': 'root'}
        self.stack = ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch.object(api, 'get_db_connection', return_value=self.conn))
        for name in ('ensure_issue_inspector_schema', 'ensure_inspection_completion_schema', 'auto_complete_overdue_inspections',
                     'close_db_resources', 'attach_internal_standard_tags_to_issue_rows'):
            self.stack.enter_context(patch.object(api, name))

    def issue_page(self, **filters):
        with api.app.test_request_context('/api/issues', query_string={'user_id': 1, 'page': 1, 'page_size': 1, **filters}):
            response = api.get_issues()
        self.assertEqual(response.status_code, 200)
        return response.get_json()

    def test_issue_current_links_and_tag_filter_match_without_overwriting_history(self):
        self.cur.execute("""
            CREATE TEMP TABLE inspection_internal_standards (id int, internal_standard_id text, content text, is_active bool);
            CREATE TEMP TABLE inspection_internal_standard_links (internal_standard_id int, external_standard_id int, external_inspection_table_id int);
            CREATE TEMP TABLE inspection_internal_standard_tag_links (internal_standard_id int, tag_id int);
            CREATE TEMP TABLE inspection_internal_standard_tags (id int, group_id int, tag_name text, tag_key text, sort_order int);
            CREATE TEMP TABLE inspection_internal_standard_tag_groups (id int, group_name text, group_type text, is_system bool, color text, sort_order int);
            INSERT INTO inspection_internal_standards VALUES (1,'CS10','甲',true),(2,'CS2','乙',false);
            INSERT INTO inspection_internal_standard_links VALUES (1,100,1),(2,100,1),(2,101,1);
            INSERT INTO inspection_internal_standard_tag_links VALUES (2,10);
            INSERT INTO inspection_internal_standard_tags VALUES (10,1,'防火','fire',1);
            INSERT INTO inspection_internal_standard_tag_groups VALUES (1,'安全','custom',false,'#000000',1);
            UPDATE issues SET standard_id=100 WHERE id IN (11,12);
            UPDATE issues SET internal_standard_id='CS10' WHERE id=12;
        """)
        by_code, by_external = api.fetch_issue_standard_cards(self.cur, [], [100])
        row = {'standard_id': 100}
        cards = api.issue_standard_cards(row, by_code, by_external)
        self.assertEqual([c['code'] for c in cards], ['CS2', 'CS10'])
        self.assertNotIn('internal_standard_id', row)
        self.assertFalse(cards[0]['is_active'])
        self.assertEqual([t['tag_name'] for t in cards[0]['tags']], ['防火', '100', '101', '测试检查表'])
        self.assertEqual([t['tag_name'] for t in cards[1]['tags']], ['100', '测试检查表'])
        self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, {'standard_tags': ['安全：防火']}), [11])
        self.cur.execute("UPDATE issues SET internal_standard_id='CS20、 cs2 、CS100' WHERE id=13")
        for query, ids in [
            ({'internal_standard_id': ' cs2 '}, [13, 11]),
            ({'internalStandardId': 'CS10'}, [12, 11]),
            ({'internal_standard_id': 'CS2', 'standard_id': '100'}, [11]),
            ({'internal_standard_id': 'cs2\r\nCS10,CS2', 'standard_id': '100，101'}, [12, 11]),
            ({'internal_standard_id': ['CS2', 'CS10']}, [13, 12, 11]),
            ({'standard_id': '10\t100；101'}, [12, 11]),
            ({'internal_standard_id': 'CS1'}, []),
            ({'internal_standard_id': 'CS%'}, []),
        ]:
            with self.subTest(query=query):
                page = self.issue_page(**query)
                self.assertEqual(page['total'], len(ids))
                self.assertEqual([item['id'] for item in page['items']], ids[:1])
                self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, query), ids)

        with api.app.test_request_context('/api/issues/query', method='POST', json={
            'user_id': 1, 'page': 2, 'page_size': 1, 'standard_id': '100,101', 'internal_standard_id': 'CS10,CS2'
        }):
            result = api.get_issues().get_json()
        self.assertEqual(result['total'], 2)
        self.assertEqual([item['id'] for item in result['items']], [11])

    def test_list_filter_counts_and_export_share_statuses(self):
        for status, ids in {
            '待确认': [13, 11], '待审核': [12], '待签名': [14], '已销毁': [15],
            '待整改': [16], '已闭环': [17], '站级无法整改': [18],
        }.items():
            with self.subTest(status=status):
                page = self.issue_page(status=status)
                self.assertEqual(page['total'], len(ids))
                self.assertEqual([(item['id'], item['status']) for item in page['items']], [(ids[0], status)])
                export_ids = api.fetch_issue_list_ids(self.cur, self.actor, {'status': status})
                self.assertEqual(export_ids, ids)
                excel_rows = api.fetch_issue_export_rows(self.cur, self.actor, export_ids)
                self.assertEqual([(row['id'], row['status']) for row in excel_rows], [(id_, status) for id_ in ids])
                self.assertTrue(all('inspection_completion_status' not in row for row in excel_rows))

    def test_list_progress_checks_other_pending_issues_and_latest_appeal(self):
        def stage(issue_id):
            return self.issue_page(issue_id=issue_id)['items'][0]['progress']['stage']
        self.assertEqual(stage(14), 'record_audit')
        self.cur.execute("UPDATE issues SET audit_status='approved' WHERE id=12")
        self.assertEqual(stage(14), 'sign')
        self.assertEqual(stage(16), 'rework')
        self.cur.execute("INSERT INTO inspection_issue_appeals VALUES (1,16,'rejected',now())")
        self.assertEqual(stage(16), 'appeal_return')
        self.cur.execute("UPDATE issues SET review_at=now() + interval '2 minutes' WHERE id=16")
        self.assertEqual(stage(16), 'rework')
        self.cur.execute("UPDATE issues SET status='申诉中' WHERE id=16")
        self.cur.execute("INSERT INTO inspection_issue_appeals VALUES (2,16,'quality_pending',now())")
        self.assertEqual(stage(16), 'appeal_quality')
        self.cur.execute("UPDATE inspection_tables SET table_name='非油检查表（现场）'")
        self.cur.execute("UPDATE issues SET status='待复核',non_oil_review_stage='area_return' WHERE id=16")
        self.assertEqual(stage(16), 'area_return')

    def test_two_inspectors_are_auditable_independently_of_record_completion(self):
        self.cur.execute("""
            INSERT INTO users VALUES(2,'staff',NULL,'另一位检查人',NULL);
            UPDATE issues SET inspection_id=1, inspector_id=2 WHERE id=13;
            INSERT INTO inspection_inspector_confirmations VALUES (1,2,now()),(3,1,now());
        """)
        self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, {'status':'待审核'}), [13,12])
        self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, {'status':'待确认'}), [11])
        self.assertTrue(self.issue_page(issue_id=13)['items'][0]['can_audit_issue'])
        self.assertFalse(self.issue_page(issue_id=11)['items'][0]['can_audit_issue'])
        self.assertEqual(self.issue_page(issue_id=13)['items'][0]['progress']['stage'], 'audit')
        self.assertEqual(self.issue_page(issue_id=11)['items'][0]['progress']['stage'], 'confirm')
        rows = api.fetch_issue_export_rows(self.cur, self.actor, [11,13])
        self.assertEqual({r['id']:r['status'] for r in rows},{11:'待确认',13:'待审核'})
        self.cur.execute('UPDATE issues SET inspector_id=1 WHERE id=13')
        self.assertEqual(self.issue_page(issue_id=13)['items'][0]['status'], '待确认')
        self.cur.execute('SELECT inspector_completion_status FROM inspections WHERE id=1')
        self.assertEqual(self.cur.fetchone()['inspector_completion_status'], '待检查人确认')

    def test_batch_issue_ids_are_exact_and_shared_with_export(self):
        ids = '1,11\r\n17，11'
        page = self.issue_page(issue_id=ids)
        self.assertEqual(page['total'], 2)
        self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, {'issueId': ids}), [17, 11])
        self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, {'issue_id': [11,17], 'status':'待确认'}), [11])
        self.assertEqual(self.issue_page(issue_id='1')['total'], 0)

    def test_same_issue_moves_from_confirmation_to_audit_then_signature(self):
        self.assertEqual(self.issue_page(status='待确认', issue_id=11)['total'], 1)
        with api.app.test_request_context('/api/issues/11/audit', method='POST', json={'action': 'approved'}), \
             patch.object(api, 'get_authenticated_request_user_id', return_value=1), \
             patch.object(api, 'get_user_by_id', return_value=self.actor):
            response, status = api.audit_issue(11)
        self.assertEqual(status, 400)
        self.assertIn('等待检查人确认', response.get_json()['error'])
        self.cur.execute('UPDATE inspections SET inspector_completion_status=%s WHERE id=1', (api.INSPECTION_COMPLETION_DONE,))
        self.assertEqual(self.issue_page(status='待确认', issue_id=11)['total'], 0)
        row = self.issue_page(status='待审核', issue_id=11)['items'][0]
        self.assertTrue(row['can_audit_issue'])
        self.cur.execute("UPDATE issues SET audit_status='approved' WHERE id=11")
        self.assertEqual(self.issue_page(status='待审核', issue_id=11)['total'], 0)
        self.assertEqual(self.issue_page(status='待签名', issue_id=11)['items'][0]['status'], '待签名')

    def test_multiple_values_are_unioned_but_filter_fields_are_intersected(self):
        for statuses, results, ids in (
            (['待确认', '待签名', '已闭环'], [], [17, 14, 13, 11]),
            (['待确认', '待审核', '待签名', '待整改', '已销毁'], [], [16, 15, 14, 13, 12, 11]),
            ([], ['整改通过', '整改不通过'], [17, 16]),
            (['待整改', '已闭环', '站级无法整改'], ['整改通过', '通过站级无法整改'], [18, 17]),
            (['待确认', '待审核'], ['整改通过'], []),
        ):
            with self.subTest(statuses=statuses, results=results):
                filters = dict(status=statuses, review_result=results, regions=['测试片区'])
                page = self.issue_page(**{key: json.dumps(value, ensure_ascii=False) for key, value in filters.items()})
                self.assertEqual(page['total'], len(ids))
                self.assertEqual([row['id'] for row in page['items']], ids[:1])
                self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, filters), ids)
                excluded = dict(filters, regions=['不匹配'])
                self.assertEqual(api.fetch_issue_list_ids(self.cur, self.actor, excluded), [])


if __name__ == "__main__":
    unittest.main()
