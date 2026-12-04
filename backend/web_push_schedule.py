"""Daytime reminders for committed station plans, grouped by field team."""
from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import json
from zoneinfo import ZoneInfo

from psycopg2.extras import RealDictCursor
from web_push_outbox import enqueue_business

ZONE = ZoneInfo('Asia/Shanghai')
START_HOUR = 8
END_HOUR = 20
SETTLE_DELAY = timedelta(minutes=3)


def local_now():
    return datetime.now(ZONE)


def current_day():
    return local_now().date()


def allowed_hours(now):
    return START_HOUR <= now.astimezone(ZONE).hour < END_HOUR


def schedule_ttl(now):
    now = now.astimezone(ZONE)
    end = now.replace(hour=END_HOUR, minute=0, second=0, microsecond=0)
    return min(300, max(0, int((end - now).total_seconds()))) if allowed_hours(now) else 0


def snapshot(cur, user_id, day):
    cur.execute('SELECT value,md5(value::text) AS fingerprint FROM (SELECT push_schedule_snapshot(%s,%s) AS value) agenda',
                (user_id, day))
    return cur.fetchone()


def confirmed_plan(agenda, uid):
    assignment = (agenda or {}).get('assignment') or {}
    mode = assignment.get('mode')
    if mode not in ('offline', 'online'):
        return None
    owner = assignment.get('leader_id') if mode == 'offline' else uid
    if type(owner) is not int:
        return None
    group = assignment.get('group_name') or ('外勤组' if mode == 'offline' else '内勤视频组')
    stations = {}
    for task in agenda.get('tasks') or []:
        if task['mode'] == mode and (mode != 'offline' or task.get('group_name') == group):
            stations[task['station_id']] = task['station_name']
    if not stations:
        return None
    return mode, owner, group, tuple(sorted(stations.items()))


def fingerprint(plan):
    return hashlib.sha256(json.dumps(plan, ensure_ascii=False, separators=(',', ':')).encode()).hexdigest()


def event_prefix(day, plan):
    return f'daily_schedule:v2:{day.isoformat()}:{plan[0]}:{plan[1]}:{fingerprint(plan)}:'


def notice_body(plan, day):
    mode, _, group, stations = plan
    return f'{day.isoformat()} · {group} · {"外勤" if mode == "offline" else "内勤（视频）"}\n站点：' + '、'.join(name for _, name in stations)


def process_schedule_changes(connect, limit=100, *, now=None):
    now = (now or local_now()).astimezone(ZONE)
    if not allowed_hours(now):
        return 0
    day = now.date()
    conn = connect()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute('SELECT pg_try_advisory_xact_lock(12332001) AS acquired')
            if not cur.fetchone()['acquired']:
                conn.commit()
                return 0
            cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='15s'")
            cur.execute('DELETE FROM web_push_schedule_changes WHERE day<%s', (day,))
            cur.execute('''WITH changes AS MATERIALIZED (
              SELECT user_id,max(id) AS revision,max(changed_at) AS changed_at FROM web_push_schedule_changes
              WHERE day=%s GROUP BY user_id
            ), plans AS MATERIALIZED (
              SELECT c.*,s.fingerprint AS previous,push_schedule_snapshot(c.user_id,%s) AS value
              FROM changes c LEFT JOIN web_push_schedule_state s ON s.user_id=c.user_id AND s.day=%s
            ) SELECT *,md5(value::text) AS legacy_fingerprint FROM plans ORDER BY revision''', (day,day,day))
            batches = defaultdict(list)
            for row in cur.fetchall():
                plan = confirmed_plan(row['value'], row['user_id'])
                # Include a crew's most recent edit even if not all members' route lists match yet.
                key = plan[:2] if plan else ('incomplete', row['user_id'])
                batches[key].append((row, plan))
            processed = 0
            for batch in batches.values():
                if max(row['changed_at'] for row, _ in batch) > now - SETTLE_DELAY:
                    continue
                pending = defaultdict(list)
                for row, plan in batch:
                    if plan and row['previous'] not in (fingerprint(plan), row['legacy_fingerprint']):
                        pending[plan].append(row)
                for plan, rows in pending.items():
                    revision = max(row['revision'] for row in rows)
                    enqueue_business(cur,event_key=event_prefix(day,plan)+str(revision),source='daily_schedule',
                        entity_id=plan[1],title='今日巡检安排',body=notice_body(plan,day),
                        recipients=[row['user_id'] for row in rows],action_path='/notifications',
                        push_hint=f'{day.isoformat()} 巡检安排已确认，请登录查看组别和站点。')
                for row, plan in batch:
                    uid = row['user_id']
                    if plan:
                        cur.execute('''INSERT INTO web_push_schedule_state(user_id,day,fingerprint) VALUES(%s,%s,%s)
                          ON CONFLICT(user_id,day) DO UPDATE SET fingerprint=EXCLUDED.fingerprint''',
                                    (uid,day,fingerprint(plan)))
                    # Do not consume a newer commit while processing an older snapshot.
                    cur.execute('DELETE FROM web_push_schedule_changes WHERE user_id=%s AND day=%s AND id<=%s',
                                (uid,day,row['revision']))
                    processed += 1
                if processed >= limit:
                    break
        conn.commit()
        return processed
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def delivery_allowed(cur, message, user_id):
    day = current_day()
    plan = confirmed_plan(snapshot(cur,user_id,day)['value'], user_id)
    return bool(plan and message['entity_id']==plan[1]
                and (message['event_key'] or '').startswith(event_prefix(day, plan)))
