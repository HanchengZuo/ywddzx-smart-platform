"""Exercise the migration only in an explicitly supplied test database."""
from importlib import import_module
import os
import unittest
from unittest.mock import patch

import psycopg2


@unittest.skipUnless(os.getenv("ARCHIVE_TEST_DSN"), "requires a disposable PostgreSQL database")
class ArchiveTests(unittest.TestCase):
    def test_retirement_is_permanent_and_does_not_remove_shared_links(self):
        conn = psycopg2.connect(os.environ["ARCHIVE_TEST_DSN"])
        self.addCleanup(conn.close)
        self.assertTrue(conn.info.dbname.endswith("_test"))
        cur = conn.cursor()
        cur.execute("""
            CREATE TEMP TABLE inspection_tables(id int, is_active boolean, active_version_id int);
            CREATE TEMP TABLE checklist_standard_registry(standard_id int, inspection_table_id int,
                checklist_version_id int, is_deleted boolean default false);
            CREATE TEMP TABLE external_standard_status(standard_id int, is_active boolean);
            CREATE TEMP TABLE inspection_internal_standards(id int, is_active boolean default true, updated_at timestamp);
            CREATE TEMP TABLE inspection_internal_standard_links(internal_standard_id int, external_standard_id int);
            INSERT INTO inspection_tables VALUES (1,true,10),(2,true,20);
            INSERT INTO checklist_standard_registry VALUES (11,1,10),(12,1,9),(21,2,20),(22,2,20);
            INSERT INTO inspection_internal_standards(id) VALUES (1),(2),(3),(4),(5);
            INSERT INTO inspection_internal_standard_links VALUES (1,11),(1,21),(2,11),(3,12),(4,21),(5,22);
        """)
        migration = import_module('migrations.versions.20261224_002_archive_internal_standards')

        def active():
            cur.execute("SELECT id FROM inspection_internal_standards WHERE is_active ORDER BY id")
            return [row[0] for row in cur.fetchall()]

        with patch.object(migration.op, 'execute', cur.execute):
            migration.upgrade()
            self.assertEqual(active(), [1, 2, 4, 5])
            cur.execute("UPDATE inspection_tables SET active_version_id=9 WHERE id=1")
            cur.execute("UPDATE inspection_tables SET active_version_id=10 WHERE id=1")
            self.assertEqual(active(), [4, 5])
            cur.execute("INSERT INTO external_standard_status VALUES (21,false)")
            cur.execute("UPDATE external_standard_status SET is_active=true")
            self.assertEqual(active(), [5])
            cur.execute("UPDATE checklist_standard_registry SET is_deleted=true WHERE standard_id=22")
            self.assertEqual(active(), [])
            for statement in ("DELETE FROM inspection_internal_standards",
                              "UPDATE inspection_internal_standards SET is_active=true"):
                cur.execute("SAVEPOINT guard")
                with self.assertRaises(psycopg2.errors.RaiseException):
                    cur.execute(statement)
                cur.execute("ROLLBACK TO guard")
            cur.execute("SELECT count(*) FROM inspection_internal_standard_links")
            self.assertEqual(cur.fetchone()[0], 6)
            migration.downgrade()
        conn.rollback()
