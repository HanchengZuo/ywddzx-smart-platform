import os
import unittest
from unittest.mock import MagicMock

import app
import checklist_versions as editions
import highlights
from inspection_record_grouping import monthly_record_page_cte


class ChecklistModeTests(unittest.TestCase):
    def test_mode_only_does_not_require_a_version_or_active_table(self):
        for mode in ('online', 'offline'):
            where, params = ['i.station_id = %s'], [7]
            app.append_issue_list_filter_clauses(where, params, app.normalize_issue_list_filters({'checklist_mode': mode}))
            self.assertEqual(where, ['i.station_id = %s', 't.checklist_mode = %s'])
            self.assertEqual(params, [7, mode])
        with self.assertRaises(editions.InvalidChecklistMode):
            editions.append_filter([], [], [], mode='unknown')

    @unittest.skipUnless(os.getenv('ISSUE_LIFECYCLE_DB_TEST') == '1', 'temporary PostgreSQL tables only')
    def test_lists_keep_historical_and_disabled_editions_with_scope_and_explicit_versions(self):
        conn = app.get_db_connection()
        self.addCleanup(conn.close)
        cur = conn.cursor()
        self.addCleanup(cur.close)
        cur.execute("""
            CREATE TEMP TABLE inspection_tables(id int, table_name text, checklist_mode text, is_active bool, active_version_id int);
            INSERT INTO inspection_tables VALUES (1,'甲','offline',true,12),(2,'乙','online',true,22),(3,'丙','offline',false,null);
            CREATE TEMP TABLE inspection_checklist_versions(id int, inspection_table_id int, version_number int);
            INSERT INTO inspection_checklist_versions VALUES (11,1,1),(12,1,2),(21,2,1),(22,2,2),(31,3,1);
            CREATE TEMP TABLE stations(id int);
            INSERT INTO stations VALUES(1),(2);
            CREATE TEMP TABLE inspections(id int, station_id int, inspection_table_id int, checklist_version_id int, inspection_date date DEFAULT '2026-12-01');
            INSERT INTO inspections(id,station_id,inspection_table_id,checklist_version_id) VALUES
              (1,1,1,11),(2,1,1,12),(3,1,2,21),(4,1,2,22),(5,1,3,31),(6,2,1,12);
            CREATE TEMP TABLE issues AS SELECT *,id AS inspection_id,'待复核'::text AS status,'approved'::text AS audit_status FROM inspections;
            CREATE TEMP TABLE inspection_highlights AS SELECT * FROM issues;
        """)
        core = MagicMock()
        core.build_issue_list_visibility_scope.side_effect = lambda *args, **kwargs: (['i.station_id=1'], [])

        def check(query, tables, expected):
            def ids(sql, params):
                cur.execute(sql, params)
                return sorted(row['id'] for row in cur.fetchall())

            source = dict(checklist_mode=query, inspection_tables=tables)
            where, params = ['i.station_id=1'], []
            app.append_issue_list_filter_clauses(where, params, app.normalize_issue_list_filters(source))
            select = 'SELECT i.id FROM issues i JOIN inspection_tables t ON t.id=i.inspection_table_id '
            self.assertEqual(ids(select + 'WHERE ' + ' AND '.join(where), params), expected)
            clause, params = app.build_pending_review_filters(source)
            self.assertEqual(ids(select + clause + ' AND i.station_id=1', params), expected)
            clause, params = highlights.filters(core, cur, {}, dict(checklist_mode=query, table=tables))
            self.assertEqual(ids(select.replace('issues i', 'inspection_highlights i') + 'WHERE ' + clause, params), expected)
            where, params = ['ins.station_id=1'], []
            editions.append_filter(where, params, tables, mode=query, version_column='ins.checklist_version_id')
            page = monthly_record_page_cte('WHERE ' + ' AND '.join(where))
            self.assertEqual(ids(f'WITH {page} SELECT id FROM filtered_ids', [*params, 1, 0]), expected)

        check('', [], [1, 2, 3, 4, 5])
        check('offline', [], [1, 2, 5])
        check('online', [], [3, 4])
        check('offline', ['甲'], [1, 2])
        check('online', ['乙 · v1'], [3])
        check('offline', ['乙 · v1'], [])
