"""Unlocked stations and separate, confirmation-based video progress."""
import logging
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from flask import g, jsonify, request
from station_plan_eligibility import plan_field
from inspection_schedule_catalog import COLUMNS, REGION_SUFFIX, roster
from schedule_row_state import linked_started_query
from schedule_completion import completed_record_sql


PERMISSION = 'view_scheduling_map'


def period(source, today=None):
    today = today or datetime.now(ZoneInfo('Asia/Shanghai')).date()
    mode = source.get('mode', 'offline')
    if mode not in ('offline', 'online'):
        raise ValueError('请选择现场或视频检查。')

    def number(key, default, low, high):
        value = source.get(key, default)
        if isinstance(value, bool) or not str(value).isdigit() or not low <= int(value) <= high:
            raise ValueError('年份须为2000至2100年，季度为1至4，月份为1至12。')
        return int(value)

    year = number('year', today.year, 2000, 2100)
    if mode == 'offline':
        if source.get('month') not in (None, ''):
            raise ValueError('现场检查按季度统计，请选择年份和季度。')
        selected = number('quarter', (today.month-1)//3+1, 1, 4)
        month = (selected-1)*3+1
        start = date(year, month, 1)
        end = date(year+1, 1, 1) if selected == 4 else date(year, month+3, 1)
        label = f'{year}年第{selected}季度'
    else:
        if source.get('quarter') not in (None, ''):
            raise ValueError('视频检查按月统计，请选择年份和月份。')
        selected = number('month', today.month, 1, 12)
        start = date(year, selected, 1)
        end = date(year+1, 1, 1) if selected == 12 else date(year, selected+1, 1)
        label = f'{year}年{selected}月'
    return dict(mode=mode, year=year, **{'quarter' if mode == 'offline' else 'month': selected},
                label=label, date_from=start.isoformat(), date_to=(end-timedelta(days=1)).isoformat()), start, end


def coverage(cur, chosen, start, end, station_scope, table_scope):
    mode = chosen['mode']
    station_where, station_params = station_scope
    station_where = [*station_where, f's.{plan_field(mode)} = TRUE']
    table_where, table_params = table_scope
    entries = roster(mode)
    # Do not report partial checklist visibility as full station completion.
    completion_summary = completion_region = ''
    completion_sql = 'FALSE'
    if mode == 'online':
        required = len(COLUMNS[mode])
        completion_sql = f"""COUNT(DISTINCT t.id)={required}
          AND BOOL_AND(({completed_record_sql("'online'")}) IS TRUE)"""
        completed_count = f"""CASE WHEN (SELECT COUNT(*) FROM eligible_tables)={required}
          THEN COUNT(*) FILTER(WHERE completed) END"""
        completion_summary = f"'completed', {completed_count},"
        completion_region = f"{completed_count} AS completed,"
    if mode == 'offline':
        other_locks, other_params = linked_started_query(
            chosen, ('station_id IN (SELECT station_id FROM station_scope)', []),
            ('t.id IN (SELECT id FROM locking_tables)', []))
    else:
        other_locks = '''SELECT station_id FROM inspection_schedule_video_exceptions
                         WHERE year=%s AND month=%s'''
        other_params = [chosen['year'], chosen['month']]

    # Resolve unique active columns before applying user scope, just like the board.
    # Keep exempt columns eligible: even an all-exempt selection still has a roster.
    cur.execute(f'''WITH visible_tables AS MATERIALIZED (
        SELECT t.id FROM inspection_tables t WHERE {' AND '.join(table_where or ['TRUE'])}
      ), eligible_tables AS MATERIALIZED (
        SELECT MIN(id) AS id FROM inspection_tables
        WHERE is_active AND checklist_mode=%s AND table_name=ANY(%s)
        GROUP BY table_name HAVING COUNT(*)=1 AND MIN(id) IN (SELECT id FROM visible_tables)
      ), locking_tables AS MATERIALIZED (
        SELECT t.id FROM visible_tables t CROSS JOIN inspection_schedule_lock_policy p
        WHERE p.id=1 AND NOT (t.id=ANY(p.exempt_table_ids))
      ), station_scope AS MATERIALIZED (
        SELECT s.id AS station_id,s.station_name,COALESCE(NULLIF(TRIM(s.region),''),'未填写片区') AS region,
          s.address,s.longitude,s.latitude,s.status
        FROM stations s JOIN unnest(%s::text[], %s::text[]) AS r(region,name)
          ON r.name=TRIM(s.station_name) AND r.region=regexp_replace(TRIM(COALESCE(s.region,'')),%s,'')
        WHERE {' AND '.join(station_where)}
      ), other_locks AS MATERIALIZED (
        {other_locks}
      ), progress AS MATERIALIZED (
        SELECT ins.station_id, BOOL_OR(lt.id IS NOT NULL) AS started,
          {completion_sql} AS completed
        FROM inspections ins
        JOIN eligible_tables t ON t.id=ins.inspection_table_id
        LEFT JOIN locking_tables lt ON lt.id=t.id
        JOIN station_scope s ON s.station_id=ins.station_id
        WHERE ins.inspection_date >= %s AND ins.inspection_date < %s
        GROUP BY ins.station_id
      ), evaluated AS MATERIALIZED (
        SELECT s.*,COALESCE(c.started,FALSE) OR s.station_id IN (SELECT station_id FROM other_locks) AS checked,
          c.completed,
          COALESCE(s.longitude BETWEEN -180 AND 180 AND s.latitude BETWEEN -90 AND 90
            AND NOT (s.longitude=0 AND s.latitude=0),FALSE) AS has_coordinates
        FROM station_scope s LEFT JOIN progress c ON c.station_id=s.station_id
        WHERE EXISTS(SELECT 1 FROM eligible_tables)
      ) SELECT json_build_object(
        'has_tables',EXISTS(SELECT 1 FROM eligible_tables),
        'summary',(SELECT json_build_object('total',COUNT(*),'checked',COUNT(*) FILTER(WHERE checked),
          {completion_summary} 'remaining',COUNT(*) FILTER(WHERE NOT checked),
          'missing_coordinates',COUNT(*) FILTER(WHERE NOT checked AND NOT has_coordinates)) FROM evaluated),
        'regions',(SELECT COALESCE(json_agg(r ORDER BY region),'[]') FROM (
          SELECT region,COUNT(*) AS total,COUNT(*) FILTER(WHERE checked) AS checked,
            {completion_region} COUNT(*) FILTER(WHERE NOT checked) AS remaining,
            COUNT(*) FILTER(WHERE NOT checked AND NOT has_coordinates) AS missing_coordinates
          FROM evaluated GROUP BY region) r),
        'stations',(SELECT COALESCE(json_agg(r ORDER BY region,station_name,station_id),'[]') FROM (
          SELECT station_id,station_name,region,address,longitude,latitude,status,has_coordinates
          FROM evaluated WHERE NOT checked) r)
      ) AS data''', [*table_params, mode, [col[2] for col in COLUMNS[mode]],
                     [region for region, _ in entries], [name for _, name in entries], REGION_SUFFIX,
                     *station_params, *other_params, start, end])
    return dict(cur.fetchone()['data'], period=chosen,
                generated_at=datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds'))


def register_scheduling_map(app, *, connect, has_permission, scope):
    @app.get('/api/scheduling-map')
    def get_scheduling_map():
        user = getattr(g, 'current_user', None)
        if not user:
            return jsonify(success=False, error='请先登录。'), 401
        conn = cur = None
        try:
            conn = connect()
            cur = conn.cursor()
            if not has_permission(cur, user, PERMISSION):
                return jsonify(success=False, error='当前账号无权查看排班地图。'), 403
            chosen, start, end = period(request.args)
            station_scope, table_scope = scope(cur, user)
            cur.execute("SET LOCAL statement_timeout = '10s'")
            result = coverage(cur, chosen, start, end, station_scope, table_scope)
            response = jsonify(success=True, **result)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        except ValueError as exc:
            return jsonify(success=False, error=str(exc)), 400
        except Exception:
            logging.exception('Scheduling map coverage query failed')
            return jsonify(success=False, error='站点锁定状态暂时无法读取，请稍后重试。'), 500
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
