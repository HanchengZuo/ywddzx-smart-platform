"""Public external standard numbers, backed by globally unique BIGINT keys."""
import re

# Each page holds every possible INTEGER checklist base without crossing into
# another checklist's 1000-number range. Page 0 keeps all existing numbers.
PAGE = 3_000_000_000
BLOCK = 1000
MAX_KEY = 2**53 - 1  # exact in the browser


def ordinal(number, base):
    page, raw = divmod(int(number), PAGE)
    if not base <= raw < base + BLOCK:
        return None
    return page * BLOCK + raw - base


def number_at(base, offset):
    page, tail = divmod(offset, BLOCK)
    number = page * PAGE + base + tail
    if number > MAX_KEY:
        raise ValueError('外部规范编号超出可用范围。')
    return number


def display(number):
    text = str(number or '')
    if not text.isdecimal() or int(text) < PAGE:
        return text
    page, raw = divmod(int(text), PAGE)
    letters = ''
    while page:
        page, index = divmod(page - 1, 26)
        letters = chr(65 + index) + letters
    return f'{raw // BLOCK}{letters}{raw % BLOCK:03d}'


def decode(value):
    text = str(value).strip().upper()
    match = re.fullmatch(r'([1-9][0-9]{0,6})([A-Z]{1,5})([0-9]{3})', text)
    if not match:
        return text
    base = int(match[1]) * BLOCK
    page = 0
    for ch in match[2]:
        page = page * 26 + ord(ch) - 64
    number = page * PAGE + base + int(match[3])
    return str(number) if base < 2**31 and number <= MAX_KEY else text


def plan(base, occupied, reusable, count):
    # Never fill implicit gaps in imported legacy ranges. Only explicit deletions
    # are eligible, including a deleted tail from a draft of another version.
    high = max((index for n in occupied if (index := ordinal(n, base)) is not None), default=-1)
    numbers = sorted(n for n in reusable if n not in occupied
                     and (index := ordinal(n, base)) is not None and index < high)[:count]
    numbers.extend(number_at(base, high + 1 + i) for i in range(count - len(numbers)))
    return numbers


def allocation(cur, table_id, base, live, count, *, claim):
    """Caller holds the checklist and physical table locks through insertion."""
    cur.execute("""
        SELECT standard_id, is_deleted FROM checklist_standard_registry
        WHERE inspection_table_id=%s FOR UPDATE
    """, (table_id,))
    occupied = set(live)
    deleted = set()
    for row in cur.fetchall():
        (deleted if row['is_deleted'] else occupied).add(row['standard_id'])
    if deleted:
        # Even an archived internal link, a score adjustment or a configured
        # audit rule must never silently start pointing at different content.
        cur.execute("""
            SELECT n FROM unnest(%s::bigint[]) AS candidates(n)
            WHERE EXISTS (SELECT 1 FROM used_issue_standard_ids WHERE standard_id=n)
               OR EXISTS (SELECT 1 FROM inspection_internal_standard_links WHERE external_standard_id=n)
               OR EXISTS (SELECT 1 FROM inspection_auto_audit_rules WHERE external_standard_id=n)
               OR EXISTS (SELECT 1 FROM inspection_auto_audit_logs WHERE external_standard_id=n)
               OR EXISTS (SELECT 1 FROM station_score_adjustments WHERE standard_id=n)
               OR EXISTS (SELECT 1 FROM inspection_report_safety_requirements WHERE external_standard_id=n::text)
        """, (list(deleted),))
        occupied.update(row['n'] for row in cur.fetchall())
    numbers = plan(base, occupied, deleted - occupied, count)
    recycle = list(deleted.intersection(numbers))
    if claim and recycle:
        cur.execute("""
            WITH released AS (
                DELETE FROM checklist_standard_registry
                WHERE inspection_table_id=%s AND is_deleted AND standard_id=ANY(%s)
                RETURNING inspection_table_id, checklist_version_id, standard_id, archived_data
            )
            INSERT INTO checklist_version_events(inspection_table_id, checklist_version_id, action, detail)
            SELECT inspection_table_id, checklist_version_id, '回收未使用规范编号',
                   jsonb_build_object('standard_id',standard_id,'archived_data',archived_data)
            FROM released
        """, (table_id, recycle))
        cur.execute('DELETE FROM external_standard_status WHERE standard_id=ANY(%s)', (recycle,))
    return numbers
