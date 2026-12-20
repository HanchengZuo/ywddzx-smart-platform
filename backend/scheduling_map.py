"""Scoped station locks, completion and outstanding checklist evidence."""
import logging
from datetime import datetime
from zoneinfo import ZoneInfo

from flask import g, jsonify, request
from station_plan_eligibility import plan_field
from inspection_schedule_catalog import COLUMNS, REGION_SUFFIX, roster
from schedule_row_state import linked_started_query
from schedule_completion import completed_record_sql
from schedule_period import field_mode, period


PERMISSION = 'view_scheduling_map'


def describe_gaps(station, mode):
    recorded = station.pop('recorded') or []
    unconfirmed = station.pop('unconfirmed') or []
    other_lock = station.pop('other_lock')
    video_applies = station.pop('video_applies')
    exception = mode == 'online' and other_lock
    station['lock_reason'] = 'exception' if exception else 'linked' if other_lock else 'record'
    gaps = []
    for key, _, name in COLUMNS[mode]:
        if key == 'metering_video' and not video_applies:
            continue
        if name in recorded and name not in unconfirmed:
            continue
        status = 'exempt' if exception else 'pending' if name in unconfirmed else 'missing'
        gaps.append(dict(key=key, name=name, status=status))
    station['gaps'] = gaps


def coverage(cur, chosen, start, end, station_scope, table_scope):
    mode = chosen['mode']
    station_where, station_params = station_scope
    station_where = [*station_where, f's.{plan_field(field_mode(mode))} = TRUE']
    table_where, table_params = table_scope
    entries = roster(mode)
    columns = COLUMNS[mode]
    table_modes = ['online' if key == 'metering_video' else field_mode(mode) for key, _, _ in columns]
    applicable = 'TRUE'
    visible_station = 'EXISTS(SELECT 1 FROM eligible_tables)'
    # Do not report partial checklist visibility as full station completion.
    if mode in ('offline', 'online'):
        required = len(columns)
        # Lock exemptions still count towards completion. Repeated visits cannot fill a missing column.
        completion_sql = f"COUNT(DISTINCT t.id)={required}"
        if mode == 'online':
            completion_sql += f" AND BOOL_AND(({completed_record_sql('t.checklist_mode')}) IS TRUE)"
        verifiable = f"(SELECT COUNT(*) FROM eligible_tables)={required}"
    else:
        # As in the annual plan, either applicable metering record covers the station.
        applicable = "(t.checklist_mode='offline' OR s.monitoring_status='未运行')"
        visible_station = f'EXISTS(SELECT 1 FROM eligible_tables t WHERE {applicable})'
        completion_sql = f"BOOL_OR(({completed_record_sql('t.checklist_mode')}) IS TRUE)"
        verifiable = """EXISTS(SELECT 1 FROM eligible_tables WHERE checklist_mode='offline')
          AND (s.monitoring_status IS DISTINCT FROM '未运行'
               OR EXISTS(SELECT 1 FROM eligible_tables WHERE checklist_mode='online'))"""
    completed_count = "CASE WHEN BOOL_AND(verifiable) THEN COUNT(*) FILTER(WHERE completed) END"
    if mode in ('offline', 'annual'):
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
        SELECT MIN(t.id) AS id,t.checklist_mode,t.table_name FROM inspection_tables t
        JOIN unnest(%s::text[],%s::text[]) AS col(name,mode)
          ON t.table_name=col.name AND t.checklist_mode=col.mode
        WHERE t.is_active
        GROUP BY t.table_name,t.checklist_mode HAVING COUNT(*)=1 AND MIN(t.id) IN (SELECT id FROM visible_tables)
      ), locking_tables AS MATERIALIZED (
        SELECT t.id FROM visible_tables t CROSS JOIN inspection_schedule_lock_policy p
        WHERE p.id=1 AND NOT (t.id=ANY(p.exempt_table_ids))
      ), station_scope AS MATERIALIZED (
        SELECT s.id AS station_id,s.station_name,COALESCE(NULLIF(TRIM(s.region),''),'未填写片区') AS region,
          s.address,s.longitude,s.latitude,s.status,s.monitoring_status
        FROM stations s JOIN unnest(%s::text[], %s::text[]) AS r(region,name)
          ON r.name=TRIM(s.station_name) AND r.region=regexp_replace(TRIM(COALESCE(s.region,'')),%s,'')
        WHERE {' AND '.join(station_where)}
      ), other_locks AS MATERIALIZED (
        {other_locks}
      ), progress AS MATERIALIZED (
        SELECT ins.station_id, BOOL_OR(lt.id IS NOT NULL) AS started,
          array_agg(DISTINCT t.table_name) AS recorded,
          array_agg(DISTINCT t.table_name) FILTER(
            WHERE ({completed_record_sql('t.checklist_mode')}) IS NOT TRUE) AS unconfirmed,
          {completion_sql} AS completed
        FROM inspections ins
        JOIN eligible_tables t ON t.id=ins.inspection_table_id
        LEFT JOIN locking_tables lt ON lt.id=t.id
        JOIN station_scope s ON s.station_id=ins.station_id
        WHERE ins.inspection_date >= %s AND ins.inspection_date < %s AND {applicable}
        GROUP BY ins.station_id
      ), evaluated AS MATERIALIZED (
        SELECT s.*,COALESCE(c.started,FALSE) OR l.station_id IS NOT NULL AS checked,
          l.station_id IS NOT NULL AS other_lock, ({verifiable}) AS verifiable,
          c.completed,c.recorded,c.unconfirmed,
          COALESCE(s.longitude BETWEEN -180 AND 180 AND s.latitude BETWEEN -90 AND 90
            AND NOT (s.longitude=0 AND s.latitude=0),FALSE) AS has_coordinates
        FROM station_scope s LEFT JOIN progress c ON c.station_id=s.station_id
        LEFT JOIN (SELECT DISTINCT station_id FROM other_locks) l ON l.station_id=s.station_id
        WHERE {visible_station}
      ) SELECT json_build_object(
        'has_tables',EXISTS(SELECT 1 FROM eligible_tables),
        'summary',(SELECT json_build_object('total',COUNT(*),'checked',COUNT(*) FILTER(WHERE checked),
          'completed',{completed_count}, 'remaining',COUNT(*) FILTER(WHERE NOT checked),
          'missing_coordinates',COUNT(*) FILTER(WHERE NOT checked AND NOT has_coordinates)) FROM evaluated),
        'regions',(SELECT COALESCE(json_agg(r ORDER BY region),'[]') FROM (
          SELECT region,COUNT(*) AS total,COUNT(*) FILTER(WHERE checked) AS checked,
            {completed_count} AS completed, COUNT(*) FILTER(WHERE NOT checked) AS remaining,
            COUNT(*) FILTER(WHERE NOT checked AND NOT has_coordinates) AS missing_coordinates
          FROM evaluated GROUP BY region) r),
        'stations',(SELECT COALESCE(json_agg(r ORDER BY region,station_name,station_id),'[]') FROM (
          SELECT station_id,station_name,region,address,longitude,latitude,status,has_coordinates
          FROM evaluated WHERE NOT checked) r),
        'incomplete_stations',(SELECT COALESCE(json_agg(r ORDER BY region,station_name,station_id),'[]') FROM (
          SELECT station_id,station_name,region,address,longitude,latitude,status,has_coordinates,
            other_lock,monitoring_status='未运行' AS video_applies,recorded,unconfirmed
          FROM evaluated WHERE checked AND verifiable AND completed IS NOT TRUE) r)
      ) AS data''', [*table_params, [col[2] for col in columns], table_modes,
                     [region for region, _ in entries], [name for _, name in entries], REGION_SUFFIX,
                     *station_params, *other_params, start, end])
    data = cur.fetchone()['data']
    for station in data['incomplete_stations']:
        describe_gaps(station, mode)
    return dict(data, period=chosen,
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
                return jsonify(success=False, error='当前账号无权查看巡检进度地图。'), 403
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
