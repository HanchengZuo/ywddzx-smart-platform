"""Row-level execution locks and a read-only view of today's saved dispatch."""
from inspection_schedule_catalog import COLUMNS


def cell_started(cell):
    return bool(cell.get('record_count') or cell.get('unconfirmed_count'))


def cell_available_for_planning(cell):
    return cell['status'] in ('assigned', 'unassigned') and not cell_started(cell)


def linked_started_stations(cur, chosen, station_ids, exempt):
    if chosen['mode']=='online' or not station_ids:
        return set()
    query, params = linked_started_query(chosen, ('station_id=ANY(%s)', [station_ids]),
                                        ('NOT (t.id=ANY(%s))', [sorted(exempt)]))
    cur.execute(query, params)
    return {r['station_id'] for r in cur.fetchall()}


def linked_started_query(chosen, station_filter, table_filter):
    """Share the linked-board rule with the map's single query. Predicates are server SQL."""
    station_sql, station_params = station_filter
    table_sql, table_params = table_filter
    # Only the same saved team/day links the two field boards. Independent plans
    # must not inherit one another's locks, nor may linked plans evade a start.
    linked_mode = 'offline' if chosen['mode'] == 'annual' else 'annual'
    table_names = [c[2] for c in COLUMNS[linked_mode]]
    # Check each linked station/period once, not once per pair of checklist cells.
    query = f'''WITH sources AS MATERIALIZED (
        SELECT DISTINCT station_id,scheduled_date,inspector_ids
        FROM inspection_schedule_cells
        WHERE mode=%s AND year=%s AND period_number=%s AND ({station_sql})
          AND scheduled_date IS NOT NULL AND jsonb_array_length(inspector_ids)>0
      ), linked_periods AS MATERIALIZED (
        SELECT DISTINCT linked.station_id,
          date_trunc(CASE WHEN linked.mode='annual' THEN 'year' ELSE 'quarter' END,linked.scheduled_date::timestamp)::date AS start_day
        FROM sources src JOIN inspection_schedule_cells linked
          ON linked.station_id=src.station_id AND linked.scheduled_date=src.scheduled_date
          AND linked.inspector_ids=src.inspector_ids AND linked.mode=%s
        WHERE linked.year=EXTRACT(YEAR FROM linked.scheduled_date)::int
          AND linked.period_number=CASE WHEN linked.mode='annual' THEN 1 ELSE EXTRACT(QUARTER FROM linked.scheduled_date)::int END
      ), definitions AS (
        SELECT MIN(id) AS id,checklist_mode FROM inspection_tables
        WHERE is_active=TRUE AND table_name=ANY(%s)
          AND checklist_mode=CASE WHEN table_name=%s THEN 'online' ELSE 'offline' END
        GROUP BY table_name,checklist_mode HAVING COUNT(*)=1
      )
      SELECT DISTINCT lp.station_id FROM linked_periods lp JOIN stations s ON s.id=lp.station_id
      WHERE EXISTS (
        SELECT 1 FROM inspections ins JOIN definitions t ON t.id=ins.inspection_table_id
        WHERE ins.station_id=lp.station_id
          AND ({table_sql})
          AND ins.inspection_date>=lp.start_day AND ins.inspection_date<lp.start_day+%s::interval
          AND (t.checklist_mode='offline' OR s.monitoring_status='未运行')
      )'''
    return query, [chosen['mode'], chosen['year'], 1 if chosen['mode']=='annual' else chosen['quarter'],
                   *station_params, linked_mode, table_names, COLUMNS['annual'][1][2], *table_params,
                   '1 year' if linked_mode=='annual' else '3 months']


def today_assignments(boards, day):
    """Saved plans, including completed items; never infer dispatch from a preview."""
    grouped={}
    for board in boards:
        mode='online' if board['period']['mode']=='online' else 'offline'
        for row in board['rows']:
            for col in board['columns']:
                cell=row['cells'][col['key']]
                if cell['scheduled_date']!=day.isoformat() or not cell['assignees']:
                    continue
                ids=tuple(sorted(p['id'] for p in cell['assignees']))
                team=cell['plan_team']
                key=(mode,ids,team['leader_id'] if team else None)
                group=grouped.setdefault(key,dict(mode=mode,name=team['name'] if team else '、'.join(p['display_name'] for p in cell['assignees']),
                    people=team['members'] if team else cell['assignees'],stations={}))
                station=group['stations'].setdefault(row['station_id'],dict(station_id=row['station_id'],station_name=row['station_name'],
                    region=row['region'],locked=False,cells=[]))
                station['locked']=station['locked'] or row.get('locked',False)
                if cell.get('video_exception'):
                    station['video_exception']=cell['video_exception']
                station['cells'].append(dict(key=f"{board['period']['mode']}:{col['key']}",
                    label=('计量' if board['period']['mode']=='annual' else '')+col['label'],
                    status=cell['status'],record_count=cell['record_count'],unconfirmed_count=cell.get('unconfirmed_count',0)))
    result=[]
    for index,group in enumerate(grouped.values()):
        stations=list(group['stations'].values())
        cells=[c for s in stations for c in s['cells'] if c['status']!='unavailable']
        result.append(dict(group,key=str(index),stations=stations,completed=sum(c['status']=='completed' for c in cells),
                           exempted=sum(c['status']=='exception' for c in cells),total=len(cells)))
    return result
