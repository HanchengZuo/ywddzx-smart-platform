"""Deterministic, review-before-save balancing. No AI calls or daily background jobs."""
import hashlib
import json
import logging
from collections import Counter
from datetime import timedelta
from flask import g, jsonify, request
from inspection_schedule import EDIT_PERMISSION, VIEW_PERMISSION, read_board, save_cell
from schedule_common import ScheduleConflict, day_value, lock_schedule, require_workday, today
from schedule_period import period
from annual_metering_plan import plan_state
from schedule_row_state import cell_available_for_planning, today_assignments
from schedule_smart import planning_board, replacement_summary, protected_daily_stations, apply_smart_plan
from schedule_quotas import read_quotas, save_quotas
from staff_availability import available_people, excluded_reason
from schedule_dates import planning_days, eligible_dates
from staff_actuals import actuals_window, assert_actuals_window
from staff_daily_teams import group_assignments, team_days
from schedule_routes import ORIGIN_ADDRESS, ORIGIN_POINT, coordinate, regional_coverage, regional_targets
from schedule_driving_routes import ALGORITHM, MAX_METERS, MAX_SECONDS, DrivingPlanNeeded, driving_request, resolve_driving_plan
from driving_errors import DrivingUnavailable
from schedule_completion import completed_record_sql, task_checklist_mode_sql
from schedule_task_progress import coverage_end_sql
from schedule_history import historical_dispatch


def workload(cur, ids, start, end, *, include_plans=True):
    cur.execute(f'''WITH participants AS (
      SELECT id AS inspection_id,inspector_id FROM inspections WHERE inspection_date >= %s AND inspection_date < %s
      UNION SELECT i.inspection_id,i.inspector_id FROM issues i JOIN inspections ins ON ins.id=i.inspection_id
        WHERE ins.inspection_date >= %s AND ins.inspection_date < %s
    ), units AS (
      SELECT p.inspector_id AS uid,t.checklist_mode AS mode,ins.inspection_date AS day,ins.station_id
      FROM participants p JOIN inspections ins ON ins.id=p.inspection_id
      JOIN inspection_tables t ON t.id=ins.inspection_table_id
      WHERE p.inspector_id=ANY(%s) AND t.checklist_mode IN ('offline','online') AND ins.inspection_date<=%s
        AND {completed_record_sql('t.checklist_mode')}
      UNION
      SELECT task.user_id,task.mode,task.scheduled_date,task.station_id FROM inspection_schedule_tasks task
      WHERE %s AND task.user_id=ANY(%s) AND task.station_id IS NOT NULL AND task.table_id IS NOT NULL
        AND (task.status='pending' OR (task.status='completed' AND EXISTS(
          SELECT 1 FROM inspection_schedule_cells c WHERE c.station_id=task.station_id AND c.column_key=task.column_key
            AND c.year=task.year AND c.period_number=task.period_number AND c.scheduled_date=task.scheduled_date
            AND c.mode=CASE WHEN task.column_key IN ('metering_site','metering_video') THEN 'annual' ELSE task.mode END
            AND c.inspector_ids=task.team_ids)))
        AND task.scheduled_date >= %s AND task.scheduled_date < %s
        AND (task.mode='online' OR task.scheduled_date>=%s)
      AND NOT EXISTS(SELECT 1 FROM inspections ins WHERE ins.station_id=task.station_id
        AND ins.inspection_table_id=task.table_id
        AND ins.inspection_date>=task.period_start AND ins.inspection_date<{coverage_end_sql('task')}
        AND ins.inspection_date<=%s AND {completed_record_sql(task_checklist_mode_sql())})
    ) SELECT uid,mode,COUNT(*) AS n FROM units GROUP BY uid,mode''', (start, end, start, end, ids, today(), include_plans, ids, start, end, today(), today()))
    result = {uid: dict(offline=0, online=0) for uid in ids}
    for r in cur.fetchall(): result[r['uid']][r['mode']] = r['n']
    return result


def balanced_allocation(people, demands, loads):
    """One person/day/station bundle; prefer their underrepresented quarterly mode."""
    queues = {mode: list(demands.get(mode, [])) for mode in ('offline', 'online')}
    total = {mode: sum(loads.get(p['id'], {}).get(mode, 0) for p in people) for mode in queues}
    result = []
    for p in sorted(people, key=lambda p: (sum(loads.get(p['id'], {}).values()), p['sequence'])):
        before = dict(loads.get(p['id'], dict(offline=0, online=0)))
        choices = [mode for mode, groups in queues.items() if groups]
        if not choices: break
        def score(mode):
            diff = before['offline'] - before['online'] + (1 if mode == 'offline' else -1)
            return (abs(diff), total[mode], 0 if mode == 'offline' else 1)
        mode = min(choices, key=score)
        group = queues[mode].pop(0)
        after = dict(before); after[mode] += 1; total[mode] += 1
        result.append(dict(**group, mode=mode, person=p, before=before, after=after))
    return result


def proposal(cur, actor, day, options=None, *, driving_plan=None, reserved=()):
    require_workday(cur, day)
    options = options or {}
    if options.get('strategy') not in (None,'replace_today'):
        raise ValueError('请选择有效的排班策略。')
    smart=options.get('strategy')=='replace_today'
    replacing=options.get('replace_days', (day,)) if smart else ()
    quota_settings=read_quotas(cur)
    if smart and 'quota_revision' in options and (type(options['quota_revision']) is not int or options['quota_revision']!=quota_settings['revision']):
        raise ScheduleConflict('站数配置已被其他用户修改，请重新打开智能排班后调整。')
    quotas = {mode: options.get(key, default) for mode, key, default in
              [('offline', 'offline_count', quota_settings['offline_count'] if smart else 2),
               ('online', 'online_count', quota_settings['online_count'] if smart else 3)]}
    if any(type(v) is not int or not 1 <= v <= 10 for v in quotas.values()):
        raise ValueError('每组或每人的站点数量请设置为1至10。')
    origin = ORIGIN_POINT
    people = available_people(cur, day)
    eligible = [p for p in people if p['id'] and p['available'] is True and not p['station_modes'] and not p['actual_modes']]
    if smart:
        eligible=[p for p in people if p['id'] and p['available'] is True and p['daily_assignment']
                  and not ({m['mode'] for m in p['actual_modes']}-{p['daily_assignment']['mode']})]
    demands, periods, board_tokens, boards = {}, {}, {}, {}
    coverage = []
    screening = Counter()
    quarter = (day.month - 1) // 3 + 1
    for mode in ('offline', 'online'):
        chosen, start, end = period(dict(mode=mode, year=day.year, **({'quarter': quarter} if mode == 'offline' else {'month': day.month})))
        periods[mode] = (chosen, start, end)
        board = read_board(cur, chosen, start, end)
        boards[mode]=board
        board_tokens[mode] = board['board_token']
        if smart: board=planning_board(board,day,reserved=reserved,replace_days=replacing)
        if mode == 'offline': coverage = regional_coverage(board['rows'],today())
        demands[mode] = []
        for row in board['rows']:
            if row.get('locked'):
                if mode == 'offline': screening['locked'] += 1
                continue
            assigned = any(c['status']=='assigned' and cell_available_for_planning(c) for c in row['cells'].values())
            cells = [dict(station_id=row['station_id'], column_key=c['key'], revision=row['cells'][c['key']]['revision'], label=c['label'])
                     for c in board['columns'] if row['cells'][c['key']]['status']=='unassigned' and cell_available_for_planning(row['cells'][c['key']])]
            if cells and not assigned:
                demands[mode].append(dict(station_id=row['station_id'], station_name=row['station_name'],
                  region=row['region'], address=row['address'], longitude=row['longitude'], latitude=row['latitude'], cells=cells,
                  covered=any(c['status']=='completed' for c in row['cells'].values())))
            elif mode == 'offline':
                screening['reserved' if assigned else 'unavailable'] += 1
    _, start, end = periods['offline']
    loads = workload(cur, [p['id'] for p in eligible], start, end,include_plans=not smart)
    groups = []
    eligible_by_id = {p['id']: p for p in eligible}
    # Keep a saved leader/student team together when converting personnel plans to station tasks.
    saved_team = team_days(cur, day, day + timedelta(days=1)).get(day.isoformat(), {})
    field_teams = []
    unlicensed_teams = []
    for team in group_assignments(saved_team.get('assignments', [])):
        ids = [p['id'] for p in team['members']]
        if (team['mode'] == 'offline' and all(uid in eligible_by_id for uid in ids)
                and any(eligible_by_id[uid].get('has_driving_permit') is True for uid in ids)):
            field_teams.append(team)
        elif team['mode'] == 'offline' and all(uid in eligible_by_id for uid in ids):
            unlicensed_teams.append(team['name'])
    field_teams.sort(key=lambda t: (loads[t['leader_id']]['offline'], t['leader_id']))
    warnings = []
    if unlicensed_teams:
        warnings.append('以下外勤组当前无人拥有准驾证，未派现场任务，请先调整：'+'、'.join(unlicensed_teams))
    missing = [s['station_name'] for s in demands['offline'] if not coordinate(s)]
    if missing: warnings.append('以下站点缺少有效坐标，未自动派现场任务：'+'、'.join(missing))
    if not field_teams: warnings.append('请先在人员档期保存所选日期外勤组，现场排班只按完整且至少1人拥有准驾证的外勤组安排。')
    valid = [s for s in demands['offline'] if coordinate(s)]
    metering = plan_state(cur,day.year,day.month,ignore_plan_days=replacing)
    annual_period = period(dict(mode='annual',year=day.year))
    periods['annual']=annual_period
    annual_board=read_board(cur,*annual_period)
    boards['annual']=annual_board
    board_tokens['annual']=annual_board['board_token']
    if smart: annual_board=planning_board(annual_board,day,reserved=reserved,replace_days=replacing)
    ordinary=planning_board(boards['offline'],day,reserved=reserved,replace_days=replacing) if smart else read_board(cur,*periods['offline'])
    quarter_rows={r['station_id']:r for r in ordinary['rows']}
    by_id={s['station_id']:s for s in valid}
    priority=[]
    for row in annual_board['rows']:
        qrow=quarter_rows.get(row['station_id'])
        if not qrow or row.get('locked') or qrow.get('locked') or any(
                c['status']=='assigned' and cell_available_for_planning(c) and (c.get('scheduled_date') or '')>=day.isoformat()
                for c in row['cells'].values()): continue
        if any(c['status']=='assigned' and cell_available_for_planning(c) for c in qrow['cells'].values()) or not coordinate(row): continue
        annual_cells=[dict(station_id=row['station_id'],column_key=c['key'],revision=row['cells'][c['key']]['revision'],label='计量'+c['label'])
                      for c in annual_board['columns'] if cell_available_for_planning(row['cells'][c['key']])]
        if not annual_cells: continue
        candidate=by_id.get(row['station_id']) or dict(station_id=row['station_id'],station_name=row['station_name'],region=row['region'],
            address=row['address'],longitude=row['longitude'],latitude=row['latitude'],cells=[dict(station_id=row['station_id'],column_key=c['key'],revision=qrow['cells'][c['key']]['revision'],label=c['label'])
              for c in ordinary['columns'] if qrow['cells'][c['key']]['status']=='unassigned' and cell_available_for_planning(qrow['cells'][c['key']])],covered=any(c['status']=='completed' for c in qrow['cells'].values()))
        priority.append(dict(candidate,metering_cells=annual_cells,metering_priority=True))
    batch_metering = Counter(region for region, _ in {
        (g['region'],g['station_id']) for g in reserved if g.get('metering_cells') and g['day'][:7]==day.strftime('%Y-%m')})
    limits={r['region']:max(0,r['remaining']-batch_metering[r['region']]) for r in metering['regions']}
    current_assignments = today_assignments(boards.values(), day)
    protected = protected_daily_stations(current_assignments) if smart else {}
    priority_by_id = {s['station_id']: s for s in priority if limits.get(s['region'], 0)}
    for sid, station in priority_by_id.items():
        by_id.setdefault(sid, dict(station, ordinary=False))
    station_rows = {r['station_id']: r for mode in ('annual', 'offline') for r in boards[mode]['rows']}
    team_key = lambda t: ('offline', tuple(sorted(p['id'] for p in t['members'])))
    field_teams = [t for t in field_teams if len(protected.get(team_key(t), {})) < quotas['offline']]
    anchors = [[dict(s, longitude=station_rows.get(sid, {}).get('longitude'), latitude=station_rows.get(sid, {}).get('latitude'))
                for sid, s in sorted(protected.get(team_key(t), {}).items())] for t in field_teams]
    capacities = [quotas['offline'] - len(group) for group in anchors]
    driving = resolve_driving_plan(driving_request(list(by_id.values()), len(field_teams), quotas['offline'], coverage,
                                   priority_by_id, capacities, metering_limits=limits, anchors=anchors), driving_plan)
    trips = driving['trips']
    routes = [[priority_by_id[sid] if sid in trip['metering_ids'] else by_id[sid] for sid in trip['station_ids']]
              for trip in trips]
    used = Counter(s['region'] for route in routes for s in route if s.get('metering_priority'))
    _, coverage = regional_targets(list(by_id.values()), 0, coverage)
    selected=Counter(s['region'] for route in routes for s in route)
    newly_covered=Counter(s['region'] for route in routes for s in route if not s['covered'])
    trace = driving.get('trace', {})
    coverage_targets = Counter()
    for target in trace.get('ordinary_targets', []):
        coverage_targets[target['region']] += target['count']
    for r in coverage:
        r['selected']=selected[r['region']]
        r['ordinary_selected']=selected[r['region']] - used[r['region']]
        r['ordinary_target']=coverage_targets[r['region']]
        r['newly_covered']=newly_covered[r['region']]
        r['projected_rate']=round(100*(r['checked']+r['reserved']+r['newly_covered'])/max(1,r['total']),1)
    for r in metering['regions']:
        r['proposed']=used[r['region']]
        if r['remaining']>r['proposed']:
            warnings.append(f"计量月度计划：{r['region']}尚缺{r['remaining']}站，本次安排{r['proposed']}站；未排部分继续保留，可核对候选站点、人员容量及路线限制。")
    team_routes = []
    trips_by_team = dict(zip((trip['team_index'] for trip in trips), trips))
    for index, team in enumerate(field_teams):
        trip = trips_by_team.get(index)
        stats = trace.get('teams', [])
        team_routes.append(dict(name=team['name'], slots=capacities[index],
            protected_count=len(anchors[index]), **(stats[index] if stats else {}),
            route=[dict(station_id=sid, station_name=(by_id.get(sid) or station_rows[sid])['station_name'],
                        protected=sid in trip['protected_ids'], metering=sid in trip['metering_ids'])
                   for sid in trip['route_station_ids']] if trip else [],
            seconds=trip['seconds'] if trip else None, meters=trip['meters'] if trip else None,
            legs=trip['legs'] if trip else []))
    for route, trip in zip(routes, trips):
        team = field_teams[trip['team_index']]
        representative = eligible_by_id[team['leader_id']]
        before = dict(loads[representative['id']])
        for station in route:
            after = dict(before); after['offline'] += 1
            groups.append(dict(**station, mode='offline', person=representative, before=before, after=after,
                inspector_ids=[p['id'] for p in team['members']], group_name=team['name'], team_members=team['members'],
                route_order=trip['route_station_ids'].index(station['station_id'])+1, driving_seconds=trip['seconds'], driving_meters=trip['meters'],
                driving_legs=trip['legs']))
            before = after
    video_people = [p for p in eligible if not p['daily_assignment'] or p['daily_assignment']['mode']=='online']
    if smart: video_people=[p for p in video_people if p['daily_assignment'] and p['daily_assignment']['mode']=='online']
    video_people.sort(key=lambda p: (loads[p['id']]['online'], p['sequence']))
    # Round robin shares scarce remaining stations before giving anyone a second station.
    for index in range(quotas['online']):
        for p in video_people:
            if index>=quotas['online']-len(protected.get(('online',(p['id'],)),{})): continue
            if not demands['online']: break
            station = demands['online'].pop(0)
            before = dict(loads[p['id']]); after = dict(before); after['online'] += 1
            groups.append(dict(**station, mode='online', person=p, before=before, after=after,
                               inspector_ids=[p['id']], group_name=p['display_name']))
            loads[p['id']] = after
    evidence = dict(actor=actor['id'], day=day.isoformat(), groups=groups, quotas=quotas, coverage=coverage,
                    board_tokens=board_tokens, metering=metering, algorithm=ALGORITHM, dataset_id=driving.get('dataset_id'),
                    team_revision=saved_team.get('revision', 0),strategy=options.get('strategy'),quota_revision=quota_settings['revision'],
                    replacing=[d.isoformat() for d in replacing])
    token = hashlib.sha256(json.dumps(evidence, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    return dict(day=day.isoformat(), quarter=f'{day.year}年第{quarter}季度', groups=groups, token=token,
        offline_count=quotas['offline'], online_count=quotas['online'], quota_settings=quota_settings, origin=origin, origin_address=ORIGIN_ADDRESS,
        warnings=warnings, regional_coverage=coverage, metering_plan=metering,
        current_assignments=current_assignments,
        strategy=options.get('strategy'),replacement=replacement_summary(boards.values(),day),
        personnel=dict(groups=group_assignments(saved_team.get('assignments',[])),
                       revision=saved_team.get('revision',0),updated_by_name=saved_team.get('updated_by_name',''),updated_at=saved_team.get('updated_at','')),
        driving=dict(provider='amap', applicable=any(trip['legs'] for trip in driving['trips']),
                     calculated_at=driving['calculated_at'], cache_reused=driving['cache_reused'],
                     api_requests=0, source='database', dataset_id=driving.get('dataset_id'),
                     analysis=dict(**{k: v for k, v in trace.items() if k != 'teams'},
                                   missing_coordinates=len(missing), metering_candidates=len(priority_by_id),
                                   screening=dict(total=len(boards['offline']['rows']), locked=screening['locked'],
                                                  reserved=screening['reserved'], unavailable=screening['unavailable'],
                                                  ordinary_valid=len(valid), metering_only=len(by_id)-len(valid)),
                                   selected_stations=sum(map(len, routes)), team_routes=team_routes)),
        route_method=f'新增站与同组其他站须同时满足预计驾车不超过{MAX_SECONDS // 60}分钟、{MAX_METERS // 1000}公里。在可行组合中优先补计量，再兼顾名额和季度覆盖，按驾车时间择优；不为凑满强行跨远站。',
        available_count=len(eligible), cell_count=sum(len(g['cells'])+len(g.get('metering_cells',[])) for g in groups),
        excluded=[dict(name=p['display_name'], reason=excluded_reason(p) or ('尚未保存所选日期巡检分组或分工与实绩冲突' if smart else '当天已有站点安排或巡检实绩'))
                  for p in people if p not in eligible]), periods


def register_schedule_automation(app, *, connect, has_permission, driving_service=None):
    from schedule_batch import register_batch_scheduling
    register_batch_scheduling(app, connect=connect, has_permission=has_permission, driving_service=driving_service,
                              build_proposal=proposal)

    @app.get('/api/inspection-schedule/inspection-dates')
    def station_planning_dates():
        actor=getattr(g,'current_user',None)
        if not actor: return jsonify(success=False,error='请先登录。'),401
        conn=cur=None
        try:
            conn=connect();cur=conn.cursor()
            if not has_permission(cur,actor,VIEW_PERMISSION): raise PermissionError('当前账号无权查看巡检排班。')
            dates=eligible_dates(cur,grouped=True,as_of=today())
            response=jsonify(success=True,dates=dates,today=today().isoformat())
            response.headers['Cache-Control']='private, no-store'
            return response
        except PermissionError as exc:
            return jsonify(success=False,error=str(exc)),403
        except Exception:
            logging.exception('Station planning dates failed')
            return jsonify(success=False,error='巡检安排日期暂时无法读取。'),500
        finally:
            if cur: cur.close()
            if conn: conn.close()
    @app.get('/api/inspection-schedule/quotas')
    def schedule_station_quotas():
        actor=getattr(g,'current_user',None)
        if not actor: return jsonify(success=False,error='请先登录。'),401
        conn=cur=None
        try:
            conn=connect();cur=conn.cursor()
            if not has_permission(cur,actor,VIEW_PERMISSION): raise PermissionError('当前账号无权查看巡检排班。')
            result=read_quotas(cur)
            conn.commit()
            response=jsonify(success=True,**result)
            response.headers['Cache-Control']='private, no-store'
            return response
        except PermissionError as exc:
            if conn: conn.rollback()
            return jsonify(success=False,error=str(exc)),403
        except Exception:
            if conn: conn.rollback()
            logging.exception('Schedule station quotas failed')
            return jsonify(success=False,error='站数配置暂时无法读取，请稍后重试。'),500
        finally:
            if cur: cur.close()
            if conn: conn.close()

    @app.get('/api/inspection-schedule/today')
    @app.get('/api/inspection-schedule/history')
    def saved_daily_dispatch():
        actor=getattr(g,'current_user',None)
        if not actor: return jsonify(success=False,error='请先登录。'),401
        conn=cur=None
        try:
            conn=connect();cur=conn.cursor()
            if not has_permission(cur,actor,VIEW_PERMISSION):
                raise PermissionError('当前账号无权查看巡检排班。')
            cur.execute("SET LOCAL statement_timeout='10s'")
            day=today()
            if request.path.endswith('/history'):
                result = historical_dispatch(cur, day, request.args.get('day'))
                response = jsonify(success=True, **result)
                response.headers['Cache-Control']='private, no-store'
                return response
            boards=[read_board(cur,*period(dict(mode=mode,year=day.year,**extra))) for mode,extra in (
                ('offline',dict(quarter=(day.month-1)//3+1)),('annual',{}),('online',dict(month=day.month)))]
            result=today_assignments(boards,day)
            conn.commit()
            response=jsonify(success=True,day=day.isoformat(),groups=result)
            response.headers['Cache-Control']='private, no-store'
            return response
        except PermissionError as exc:
            if conn: conn.rollback()
            return jsonify(success=False,error=str(exc)),403
        except ValueError as exc:
            return jsonify(success=False, error=str(exc)),400
        except Exception:
            if conn: conn.rollback()
            logging.exception('Saved daily dispatch failed')
            return jsonify(success=False,error='已确认排班暂时无法读取，请稍后重试。'),500
        finally:
            if cur: cur.close()
            if conn: conn.close()

    @app.post('/api/inspection-schedule/auto')
    def auto_schedule():
        actor = getattr(g, 'current_user', None)
        if not actor: return jsonify(success=False, error='请先登录。'), 401
        conn = cur = None
        try:
            conn = connect(); cur = conn.cursor()
            if not has_permission(cur, actor, VIEW_PERMISSION) or not has_permission(cur, actor, EDIT_PERMISSION):
                raise PermissionError('当前账号不能自动排班。')
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or data.get('action') not in ('preview', 'confirm'):
                raise ValueError('请选择预览或确认排班。')
            day = day_value(data.get('day', today().isoformat()))
            cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='10s'")
            if 'save_quotas' in data and type(data['save_quotas']) is not bool:
                raise ValueError('站数配置保存选项不合法。')
            if data.get('save_quotas') and (data['action'] != 'preview' or data.get('strategy') != 'replace_today'):
                raise ValueError('请在计算智能方案时保存站数配置。')
            if driving_service is None:
                raise DrivingUnavailable('驾车排班服务尚未初始化，请联系管理员。')
            if data['action'] == 'preview':
                # Gather authorized inputs without saving quotas or taking the
                # global dispatch lock. Planning reads only the road database.
                try:
                    proposal(cur, actor, day, data)
                except DrivingPlanNeeded as needed:
                    route_request = needed.request
                conn.rollback()
                cur.close(); cur = None
                conn.close(); conn = None
                driving_plan = driving_service.prepare(route_request)
                conn = connect(); cur = conn.cursor()
                if not has_permission(cur, actor, VIEW_PERMISSION) or not has_permission(cur, actor, EDIT_PERMISSION):
                    raise PermissionError('当前账号不能自动排班。')
                cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='10s'")
            else:
                # Confirmation is pinned to the preview, including its dataset.
                driving_plan = driving_service.recall(data.get('token'), actor['id'], day)
            if data['action'] == 'confirm' or data.get('save_quotas'): lock_schedule(cur)
            if data.get('save_quotas'):
                if data['action']!='preview' or data.get('strategy')!='replace_today':
                    raise ValueError('请在计算智能方案时保存站数配置。')
                current=save_quotas(cur,actor,data)
                data=dict(data,quota_revision=current['revision'])
            window = actuals_window(today())
            result, periods = proposal(cur, actor, day, data, driving_plan=driving_plan)
            if data['action'] == 'confirm':
                if result['token'] != data.get('token'): raise ScheduleConflict('档期、实绩或排班已变化，请重新预览后确认。')
                if not result['groups']: raise ValueError('当前没有可派工人员或待排班单元格。')
                if result['strategy']=='replace_today':
                    if data.get('replace_confirmed') is not True:
                        raise ValueError('请先确认替换今日未开始的排班，已开始及其他日期计划将保留。')
                    result['replaced_cell_count']=apply_smart_plan(cur,actor,result,periods,day)
                cache = {}
                for group in ([] if result['strategy']=='replace_today' else result['groups']):
                    if group.get('metering_cells'):
                        annual,annual_start,annual_end=periods['annual']
                        # Annual-first atomically fills the corresponding quarterly row.
                        for cell in group['metering_cells']:
                            save_cell(cur,actor,dict(**cell,inspector_ids=group['inspector_ids'],scheduled_date=day.isoformat()),annual,annual_start,annual_end,cache)
                        continue
                    chosen, start, end = periods[group['mode']]
                    for cell in group['cells']:
                        save_cell(cur, actor, dict(station_id=cell['station_id'], column_key=cell['column_key'], revision=cell['revision'],
                          inspector_ids=group.get('inspector_ids', [group['person']['id']]), scheduled_date=day.isoformat()), chosen, start, end, cache)
                assert_actuals_window(window,today())
                result['current_assignments']=today_assignments([read_board(cur,*p) for p in periods.values()],day)
            if data['action'] == 'preview':
                driving_service.remember(result['token'], actor['id'], day, driving_plan)
            conn.commit()
            response = jsonify(success=True, **result)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        except DrivingUnavailable as exc:
            if conn: conn.rollback()
            return jsonify(success=False, error=str(exc)), 503
        except (ValueError, PermissionError) as exc:
            if conn: conn.rollback()
            return jsonify(success=False, error=str(exc)), 409 if isinstance(exc, ScheduleConflict) else 403 if isinstance(exc, PermissionError) else 400
        except Exception:
            if conn: conn.rollback()
            logging.exception('Automatic scheduling failed')
            return jsonify(success=False, error='自动排班暂时无法处理，请稍后重试。'), 500
        finally:
            if cur: cur.close()
            if conn: conn.close()
