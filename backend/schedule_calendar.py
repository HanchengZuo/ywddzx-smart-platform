"""Shared work calendar: verified annual holiday overrides, not a weekend-only fallback."""
import json
import logging
import re
import threading
import time
from contextlib import closing
from datetime import date, timedelta
from http.client import HTTPException
from urllib.error import HTTPError
from urllib.request import urlopen

from flask import g, jsonify, request
from psycopg2.extras import Json, execute_values

from schedule_common import shanghai_now


SOURCES = (
    'https://raw.githubusercontent.com/NateScarlet/holiday-cn/master/',
    'https://fastly.jsdelivr.net/gh/NateScarlet/holiday-cn@master/',
)
LOCK_ID = 2026122701


def annual_rows(data, year):
    if not isinstance(data, dict) or data.get('year') != year:
        raise ValueError('年份不符')
    papers = data.get('papers')
    if not isinstance(papers, list) or not any(
            isinstance(url, str) and url.startswith('https://www.gov.cn/zhengce/') for url in papers):
        raise ValueError('缺少国务院公告来源')
    overrides = {}
    names = set()
    for item in data['days']:
        day = date.fromisoformat(item['date'])
        off = item['isOffDay']
        if day.year != year or day in overrides or type(off) is not bool:
            raise ValueError('日期重复或格式异常')
        if not off and day.weekday() < 5:
            raise ValueError('补班日期异常')
        overrides[day] = not off
        if off:
            names.add(item['name'])
    required = ('元旦', '春节', '清明', '劳动', '端午', '中秋', '国庆')
    # Cross-year breaks can shift one weekday. A larger discrepancy usually
    # means the downloaded list omitted holidays or weekend make-up dates.
    makeup = sum(overrides.values())
    net_days_off = sum(not work and d.weekday() < 5 for d, work in overrides.items()) - makeup
    if (not all(any(key in name for name in names) for key in required)
            or not 2 <= makeup <= 15 or not 12 <= net_days_off <= 14
            or not 23 <= len(overrides) - makeup <= 50
            or any(overrides.get(date(year, m, d)) is not False
                   for m, d in ((1, 1), (5, 1), (10, 1), (10, 2), (10, 3)))):
        raise ValueError('年度节假日或调休数据不完整')
    first = date(year, 1, 1)
    days = (first + timedelta(days=i) for i in range((date(year + 1, 1, 1) - first).days))
    return [(d, overrides.get(d, d.weekday() < 5), 'holiday-cn-' + str(year)) for d in days]


def download_year(year):
    errors = []
    for base in SOURCES:
        try:
            with urlopen(f'{base}{year}.json', timeout=5) as response:
                raw = response.read(65537)
            if len(raw) > 65536:
                raise ValueError('年度文件过大')
            return annual_rows(json.loads(raw), year), 'ok'
        except HTTPError as exc:
            errors.append('missing' if exc.code == 404 else 'offline')
        except (OSError, HTTPException):
            errors.append('offline')
        except (ValueError, TypeError, KeyError, RecursionError):
            errors.append('invalid')
    return [], 'invalid' if 'invalid' in errors else 'missing' if 'missing' in errors else 'offline'


def run_sync(conn, *, manual=False):
    # A session lock spans the network reads without holding an open transaction.
    # Callers own a short-lived connection and always close it, even on failure.
    now = shanghai_now()
    with conn.cursor() as cur:
        cur.execute('SELECT pg_try_advisory_lock(%s) AS acquired', (LOCK_ID,))
        if not cur.fetchone()['acquired']:
            return False
        cur.execute('SELECT enabled,run_at,auto_day FROM schedule_calendar_sync WHERE id=1')
        cfg = cur.fetchone()
        if not manual and (not cfg['enabled'] or cfg['auto_day'] == now.date() or now.time() < cfg['run_at']):
            return False
        conn.commit()
        fetched = {year: download_year(year) for year in (now.year, now.year + 1)}
        results = {}
        for year, (rows, state) in fetched.items():
            changed = 0
            if rows:
                # Preserve history and pre-existing calendar snapshots used by deadline policies.
                updated = execute_values(cur, """
                    INSERT INTO quality_work_calendar AS old(day,working,source) VALUES %s
                    ON CONFLICT(day) DO UPDATE SET working=EXCLUDED.working,source=EXCLUDED.source
                    WHERE old.day > (CURRENT_TIMESTAMP AT TIME ZONE 'Asia/Shanghai')::date
                      AND old.source=EXCLUDED.source AND old.working<>EXCLUDED.working
                    RETURNING day
                """, rows, page_size=366, fetch=True)
                changed = len(updated)
            results[str(year)] = dict(state=state, changed=changed)
        cur.execute("""UPDATE schedule_calendar_sync SET checked_at=CURRENT_TIMESTAMP,
            manual=%s, results=%s, auto_day=CASE WHEN %s THEN auto_day ELSE %s END WHERE id=1""",
            (manual, Json(results), manual, now.date()))
        conn.commit()
        return True


def start_calendar_worker(connect):
    def loop():
        while True:
            try:
                with closing(connect()) as conn:
                    run_sync(conn)
            except Exception:
                logging.exception('Work calendar sync failed')
            time.sleep(60 - time.time() % 60)
    threading.Thread(target=loop, name='schedule-calendar', daemon=True).start()


def calendar_status(cur):
    cur.execute("""SELECT enabled,to_char(run_at,'HH24:MI') AS run_at,
        to_char(checked_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD HH24:MI') AS checked_at,
        manual, results FROM schedule_calendar_sync WHERE id=1""")
    settings = dict(cur.fetchone())
    year = shanghai_now().year
    years = []
    for y in (year, year + 1):
        start, end = date(y, 1, 1), date(y + 1, 1, 1)
        cur.execute("""SELECT count(*) AS days, count(*) FILTER (WHERE working) AS working,
            count(*) FILTER (WHERE working AND extract(isodow FROM day)>5) AS makeup
            FROM quality_work_calendar WHERE day>=%s AND day<%s""", (start, end))
        years.append(dict(cur.fetchone(), year=y, expected=(end-start).days))
    return dict(settings, years=years)


def register_schedule_calendar(app, connect, has_permission):
    @app.route('/api/inspection-schedule/calendar', methods=['GET', 'PUT', 'POST'])
    def schedule_calendar():
        actor = getattr(g, 'current_user', None)
        if not actor:
            return jsonify(error='请先登录。'), 401
        with closing(connect()) as conn, conn.cursor() as cur:
            if not has_permission(cur, actor, 'view_inspection_schedule'):
                return jsonify(error='无权查看巡检排班。'), 403
            edit = has_permission(cur, actor, 'edit_inspection_schedule')
            if request.method in ('PUT', 'POST') and not edit:
                return jsonify(error='需要巡检排班编辑权限。'), 403
            if request.method == 'PUT':
                data = request.get_json(silent=True)
                if (not isinstance(data, dict) or type(data.get('enabled')) is not bool
                        or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', str(data.get('run_at')))):
                    return jsonify(error='请选择有效的同步时间。'), 400
                cur.execute('UPDATE schedule_calendar_sync SET enabled=%s,run_at=%s WHERE id=1',
                            (data['enabled'], data['run_at']))
                conn.commit()
            elif request.method == 'POST' and not run_sync(conn, manual=True):
                return jsonify(error='正在同步日历，请稍后再查看。'), 409
            response = jsonify(can_edit=edit, **calendar_status(cur))
            response.headers['Cache-Control'] = 'private, no-store'
            return response
