import unittest
from unittest.mock import MagicMock, patch
import app as api
from standard_history import recommend_from_history


class HistoryRecommendationTests(unittest.TestCase):
    def test_scoped_catalog_before_ai_and_history(self):
        cur = MagicMock()
        cur.fetchall.return_value = [dict(id=1, internal_standard_id='CS1', content='共同规范'),
                                     dict(id=2, internal_standard_id='CS2', content='仅视频')]
        field = dict(external_inspection_table_id=1, external_standard_id=100, inspection_table_name='甲表')
        video = dict(external_inspection_table_id=2, external_standard_id=200, inspection_table_name='乙表')
        with patch.object(api, 'fetch_internal_standard_links', return_value={1: [field, video], 2: [video]}), \
             patch.object(api, 'disabled_standard_ids', return_value=set()), \
             patch.object(api, 'get_internal_standard_fields', return_value=[]):
            catalog, items = api.build_inspection_standard_ai_catalog(cur, 'internal', {1})
            self.assertEqual([row['standard_id'] for row in catalog], ['CS1'])
            self.assertEqual(catalog[0]['inspection_table_name'], '甲表')
            self.assertEqual(items[0]['linked_externals'], [field])
            self.assertEqual(api.build_inspection_standard_ai_catalog(cur, 'internal', set()), ([], []))

    def test_high_similarity_only_and_result_cap(self):
        description = '二氧化碳灭火器没有称重记录'
        catalog = [dict(standard_id=str(i), detail_text=description) for i in range(9)]
        history = [dict(id=i, standard_id=str(i), description=description) for i in range(9)]
        result = recommend_from_history(description, catalog, history)
        self.assertEqual(len(result['recommendations']), 6)
        self.assertFalse(result['generated'])
        self.assertFalse(recommend_from_history('便利店商品价格标签缺失', catalog, history)['recommendations'])
        self.assertFalse(recommend_from_history(description, [], history)['recommendations'])
        self.assertFalse(recommend_from_history(description, catalog, ())['recommendations'])

    def test_exact_across_copy_formats_takes_priority_and_old_ids_are_read_only(self):
        catalog = [dict(standard_id='1'), dict(standard_id='2')]
        rows = [dict(id=4, standard_id=1, description='灭火器未按时称重'),
                dict(id=3, standard_id=1, description='灭火器未称重'),
                dict(id=2, standard_id=2, description='灭火器没有称重'),
                dict(id=1, standard_id=999, description='灭火器未称重')]
        result = recommend_from_history('灭火 器\n未称重。', catalog, rows)
        self.assertEqual([r['standard_id'] for r in result['recommendations']], ['1', '2'])
        match = result['recommendations'][0]['match']
        self.assertEqual((match['issue_id'], match['similarity'], match['exact']), (3, 100, True))
        self.assertEqual(result['unavailable'][0]['external_id'], '999')
        self.assertTrue(recommend_from_history('灭火器未称重', [], rows)['unavailable'])

    def test_internal_uses_current_links_for_unbound_legacy_snapshots(self):
        catalog = [dict(standard_id='CS1', linked_externals=[dict(external_standard_id=30)]),
                   dict(standard_id='CS2', linked_externals=[dict(external_standard_id=30)])]
        for snapshot, expected in [(None, ['CS1', 'CS2']), ('CS2', ['CS2']), ('CS9', ['CS1', 'CS2'])]:
            rows = [dict(id=1, standard_id=30, description='过期', internal_standard_id=snapshot)]
            result = recommend_from_history('过期', catalog, rows, 'internal')
            self.assertEqual([r['standard_id'] for r in result['recommendations']], expected)

    def test_similar_wording_and_swapped_clauses(self):
        history = [dict(id=1, standard_id=3, description='灭火器未称重，消防器材未检查')]
        for query in ('消防器材未检查，灭火器未称重', '灭火器没有称重，消防器材未检查', '消防器材未检查'):
            result = recommend_from_history(query, [dict(standard_id='3')], history)
            self.assertTrue(result['recommendations'], query)
            self.assertFalse(result['recommendations'][0]['match']['exact'])

    def test_visible_field_projection_preserves_empty(self):
        fields = [dict(field_key='show', field_label='检查项目', is_register_visible=True),
                  dict(field_key='hide', field_label='检查内容', is_register_visible=False)]
        row = dict(standard_id=1, show='可显示', hide='隐藏字段')
        result = api.serialize_standard_row([(f['field_key'], f['field_label']) for f in fields], row,
                                            api.build_register_display_field_meta(fields))
        self.assertEqual(result['register_display_text'], '检查项目：可显示')
        self.assertEqual(api.serialize_standard_row([], row, [])['register_display_text'], '')

    def test_api_uses_current_user_and_never_calls_ai(self):
        user = {'id': 12, 'role': 'station', 'station_id': 3}
        standard = dict(standard_id='1', inspection_table_name='检查表', register_display_text='项目：显示字段')
        conn = MagicMock()
        with patch.object(api, 'get_current_request_user', return_value=user), \
             patch.object(api, 'get_db_connection', return_value=conn), \
             patch.object(api, 'ensure_inspection_checklist_management_schema'), \
             patch.object(api, 'ensure_internal_standard_schema'), \
             patch.object(api, 'has_permission', return_value=True) as permission, \
             patch.object(api, 'get_inspection_standard_usage_mode', return_value={'mode': 'external'}), \
             patch.object(api, 'build_inspection_standard_ai_catalog', return_value=([standard], [standard])), \
             patch.object(api, 'fetch_manual_history', return_value=[dict(id=1, standard_id=1, description='灭火器没有称重记录')]) as fetch, \
             patch.object(api, 'generate_standard_recommendations') as ai, \
             patch.object(api, 'record_ai_usage_log') as log:
            with api.app.test_request_context('/api/inspection-standards/history-recommend', method='POST',
                    json={'description': '灭火器没有称重记录', 'user_id': 999, 'standard_source_mode': 'internal'}):
                response = api.recommend_inspection_standard_by_history()
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json['items'][0]['register_display_text'], '项目：显示字段')
            self.assertEqual(fetch.call_args.args[1:3], (user, api.build_issue_list_visibility_scope))
            self.assertEqual(response.json['items'][0]['match']['issue_id'], 1)
            ai.assert_not_called()
            log.assert_not_called()
            permission.return_value = False
            with api.app.test_request_context(json={'description': '灭火器没有称重记录'}):
                self.assertEqual(api.recommend_inspection_standard_by_history()[1], 403)
            self.assertEqual(fetch.call_count, 1)

    def test_api_requires_login_and_valid_description(self):
        with api.app.test_client() as client:
            self.assertEqual(client.post('/api/inspection-standards/history-recommend', json={'description': '灭火器没有称重记录'}).status_code, 401)
        for description in (' ', '长'*10001):
            with api.app.test_request_context(json={'description': description}):
                self.assertEqual(api.recommend_inspection_standard_by_history()[1], 400)
        with api.app.test_request_context(json={'description': '过期'}):
            self.assertEqual(api.recommend_inspection_standard_by_ai()[1], 400)
