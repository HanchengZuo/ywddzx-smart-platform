"""Daily confirmed station dispatch, independent of current roster and plan eligibility."""
from schedule_completion import completed_record_sql, task_checklist_mode_sql
from schedule_row_state import today_assignments
from schedule_task_progress import coverage_end_sql
from datetime import date


def historical_dispatch(cur, as_of, selected=None):
    # Retain a plan replaced after its scheduled day; exclude same-day withdrawals.
    kept = """(t.status <> 'cancelled' OR
              (t.created_at < t.scheduled_date + 1 AND t.cancelled_at >= t.scheduled_date + 1))"""
    cur.execute(f"""SELECT DISTINCT t.scheduled_date AS day FROM inspection_schedule_tasks t
                    WHERE t.scheduled_date < %s AND {kept} ORDER BY day DESC""", (as_of,))
    dates = [r['day'].isoformat() for r in cur.fetchall()]
    if not dates:
        return dict(day=None, dates=[], groups=[])
    if selected and selected not in dates:
        raise ValueError('请选择有已确认派工的历史日期。')
    day = selected or dates[0]
    cur.execute(f"""SELECT t.mode,t.team_ids,t.plan_team,t.station_id,t.station_name,s.region,
        t.column_key,t.table_name,t.user_id,coalesce(nullif(trim(u.real_name),''),u.username) AS name,
        w.reason,w.reporter_name,to_char(w.created_at AT TIME ZONE 'Asia/Shanghai','YYYY-MM-DD HH24:MI') AS reported_at,
        EXISTS(SELECT 1 FROM inspections ins WHERE ins.station_id=t.station_id AND ins.inspection_table_id=t.table_id
          AND ins.inspection_date>=t.period_start AND ins.inspection_date<{coverage_end_sql('t')}
          AND {completed_record_sql(task_checklist_mode_sql('t'))}) AS done
        FROM inspection_schedule_tasks t JOIN users u ON u.id=t.user_id
        LEFT JOIN stations s ON s.id=t.station_id
        LEFT JOIN inspection_schedule_video_exceptions w ON t.mode='online' AND w.station_id=t.station_id
          AND w.year=t.year AND w.month=t.period_number AND w.scheduled_date=t.scheduled_date
        WHERE t.scheduled_date=%s AND {kept} ORDER BY t.id""", (day,))
    rows = cur.fetchall()
    names = {r['user_id']:r['name'] for r in rows}
    boards = {}
    for r in rows:
        ids = tuple(sorted(r['team_ids'] or [r['user_id']]))
        key = r['column_key']
        # A task exists for each team member. Render the station/checklist once.
        people = [dict(id=i,display_name=names.get(i,'历史账号')) for i in ids]
        status = 'exception' if r['reason'] else 'completed' if r['done'] else 'pending'
        cell = dict(scheduled_date=day,assignees=people,plan_team=r['plan_team'],
                    status=status,record_count=int(r['done']))
        if r['reason']:
            cell['video_exception'] = {k:r[k] for k in ('reason','reporter_name','reported_at')}
        station = dict(station_id=r['station_id'] or r['station_name'],station_name=r['station_name'],
                       region=r['region'] or '历史站点',cells={key:cell})
        boards[r['mode'],ids,station['station_id'],key] = dict(period=dict(mode=r['mode']),
            columns=[dict(key=key,label=r['table_name'])],rows=[station])
    return dict(day=day, dates=dates, groups=today_assignments(boards.values(),date.fromisoformat(day)))
