"""One-off 18.7 production correction. Inspect by default, write only with --apply."""
import argparse
import hashlib
import json
import os
from collections import Counter, defaultdict

from psycopg2 import sql
from psycopg2.extras import Json


HIGHLIGHTS = [
    1, 2, 3, 8, 9, 25, 26, 27, 30, 33, 39, 40, 41, 43, 45, 46,
    47, 48, 50, 51, 52, 53, 54, 56, 57, 58, 59, 60, 61, 62, 63, 64,
    66, 67, 69, 70, 72, 73, 75, 76, 77, 78, 79, 80, 81, 82, 84, 85,
    86, 87, 88, 89, 90, 91, 95, 97, 99, 100, 101, 102, 103, 104, 105, 107,
    108, 109, 110, 111, 114, 117, 118, 119, 121, 122, 123, 124, 125, 126, 127, 128,
    129, 130, 131, 132, 133, 134, 135, 136, 137, 140, 141, 142, 146, 147, 148, 150,
    151, 152, 153, 154, 155, 156, 157, 158, 159, 160, 161, 163, 164, 165, 166, 168,
    171, 172, 174, 176, 177, 179, 182, 183, 184, 185, 187, 188, 189, 190, 191,
]
SOURCES = [('highlight', 'inspection_highlights', HIGHLIGHTS), ('issue', 'issues', [3314])]
SOURCE_DIGEST = 'f6e75771fb9b3b5ee3d0e0393b7f486166d1e8fc594b5e1ed43df4daa7e5e292'
EXPECTED_HISTORY = {
    'inspection_highlight_audits': 19, 'inspection_issue_flow_history': 4,
    'inspection_report_non_oil_issue_classifications': 1,
    'inspection_report_non_oil_key_issue_classifications': 1,
}


def digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def verify(condition, message):
    if not condition:
        raise RuntimeError(message)


def related_rows(cur, table, ids, lock):
    cur.execute("""SELECT child.relname AS name, a.attname AS field
        FROM pg_constraint c JOIN pg_class child ON child.oid=c.conrelid
        JOIN pg_attribute a ON a.attrelid=c.conrelid AND a.attnum=c.conkey[1]
        WHERE c.contype='f' AND c.confrelid=%s::regclass ORDER BY child.relname""", (table,))
    history = defaultdict(lambda: defaultdict(list))
    for fk in cur.fetchall():
        query = sql.SQL("SELECT {field} AS owner, to_jsonb(t) AS data FROM {table} t WHERE {field}=ANY(%s)" + lock)
        cur.execute(query.format(table=sql.Identifier(fk['name']), field=sql.Identifier(fk['field'])), (ids,))
        for row in cur.fetchall():
            history[row['owner']][fk['name']].append(row['data'])
    return history


def inspection_snapshot(cur, lock=''):
    cur.execute('SELECT to_jsonb(i) AS data FROM inspections i WHERE id=1012' + lock)
    inspection = cur.fetchone()['data']
    cur.execute('SELECT to_jsonb(i) AS data FROM issues i WHERE inspection_id=1012 AND id<>3314 ORDER BY id' + lock)
    siblings = [r['data'] for r in cur.fetchall()]
    verify(len(siblings) == 8, 'Unexpected sibling count')
    return inspection, siblings


def reclassify(cur, resolve_path, apply=False):
    cur.execute("SET LOCAL lock_timeout='3s'")
    lock = ' FOR UPDATE' if apply else ''
    cur.execute("""SELECT source_kind,source_id FROM inspection_store_panorama_sources""")
    archived = {(r['source_kind'], r['source_id']) for r in cur.fetchall()}
    expected = {(kind, i) for kind, _, ids in SOURCES for i in ids}
    records = []
    for kind, table, ids in SOURCES:
        cur.execute(f'SELECT to_jsonb(r) AS original FROM {table} r WHERE id=ANY(%s) ORDER BY id' + lock, (ids,))
        records.extend((kind, r['original']) for r in cur.fetchall())
    if not records and expected <= archived:
        return {'already_moved': len(expected)}
    verify(not archived.intersection(expected), 'Unexpected partial migration')
    verify(digest([r for _, r in records]) == SOURCE_DIGEST, 'Source rows changed; recheck before moving')
    before = inspection_snapshot(cur, lock)
    history = {kind: related_rows(cur, table, ids, lock) for kind, table, ids in SOURCES}
    counts = Counter()
    for kind, row in records:
        path = resolve_path(row['photo_path'])
        verify(path and os.path.isfile(path) and os.path.getsize(path), f"Missing photo: {kind} {row['id']}")
        counts.update({k: len(v) for k, v in history[kind][row['id']].items()})
    verify(dict(counts) == EXPECTED_HISTORY, 'Related records changed; recheck before moving')
    result = {'highlights': len(HIGHLIGHTS), 'issues': 1, 'history': dict(counts), 'applied': apply}
    if not apply:
        return result
    for kind, row in records:
        cur.execute("""INSERT INTO inspection_store_panoramas
            (station_id, inspector_id, description, photo_path, created_at)
            VALUES (%(station_id)s,%(inspector_id)s,%(description)s,%(photo_path)s,%(created_at)s) RETURNING id""", row)
        panorama_id = cur.fetchone()['id']
        cur.execute("""INSERT INTO inspection_store_panorama_sources
            (panorama_id,source_kind,source_id,original,related) VALUES (%s,%s,%s,%s,%s)""",
                    (panorama_id, kind, row['id'], Json(row), Json(history[kind][row['id']])))
    for kind, table, ids in SOURCES:
        cur.execute(f'DELETE FROM {table} WHERE id=ANY(%s) RETURNING id', (ids,))
        verify({r['id'] for r in cur.fetchall()} == set(ids), 'Source mismatch')
    verify(before == inspection_snapshot(cur), 'Inspection or siblings changed')
    return result


if __name__ == '__main__':
    import app
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    connection = app.get_db_connection()
    try:
        with connection.cursor() as cursor:
            if not args.apply:
                cursor.execute('SET TRANSACTION READ ONLY')
            result = reclassify(cursor, app.resolve_storage_abs_path, args.apply)
        connection.commit()
        print(json.dumps(result))
    finally:
        connection.close()
