"""Shared daily team snapshots and reproducible attendance-balanced grouping."""
import json
import random
from collections import defaultdict
from datetime import timedelta
from schedule_common import ScheduleConflict
from driving_permits import require_field_driver, validate_driving_teams
from inspection_schedule_catalog import roster_position
from staff_dispatch_execution import execution_locks, change_modes
from staff_leadership import can_lead, is_field_leader

FIELD_TEAM_TARGET = 3


def clean_assignments(assignments):
    return [{k: v for k, v in p.items() if k not in ('dispatch_locked', 'field_dispatched', 'lock_reason')}
            for p in assignments]


def join_unassigned(people, before, member_id, leader_id):
    person = next((p for p in people if p['id'] == member_id and p.get('available') is True), None)
    if not person or person.get('station_modes'):
        raise ValueError('只能加入今日有空、尚未编组且没有站点派工的人员。')
    mode = 'online' if leader_id is None else 'offline'
    if change_modes(person) - {mode}:
        raise ScheduleConflict('该人员已有另一种巡检实绩，不能调整到此组。')
    if person['position'] == '管理人员' and leader_id not in (None, member_id):
        raise ValueError('一个外勤组只能有一位督导组管理人员；督导组管理人员可移至内勤视频组或独立带队。')
    if leader_id == member_id:
        if not can_lead(person):
            raise ValueError('该人员未获得外勤带队资格。')
        name = f"外勤{person['display_name']}组"
    else:
        leader = next((p for p in before if p['id'] == leader_id and is_field_leader(p)), None)
        if leader_id is not None and not leader:
            raise ValueError('请选择已保存的外勤带队组或内勤视频组。')
        name = leader['group_name'] if leader else '内勤视频组'
    member = {key: person[key] for key in ('id', 'display_name', 'position')}
    member['has_driving_permit'] = person.get('has_driving_permit') is True
    return [dict(p) for p in before] + [dict(member, mode=mode, leader_id=leader_id,
                                           group_name=name if mode == 'offline' else '内勤视频组')]


def team_days(cur, start, end):
    cur.execute('''SELECT d.day::text,d.assignments,d.revision,
      COALESCE(NULLIF(TRIM(u.real_name),''),u.username,'未记录') AS updated_by_name,
      to_char(d.updated_at,'YYYY-MM-DD HH24:MI') AS updated_at
      FROM staff_daily_teams d LEFT JOIN users u ON u.id=d.updated_by
      WHERE d.day >= %s AND d.day < %s ORDER BY d.day''', (start, end))
    return {r['day']: dict(r) for r in cur.fetchall()}


def team_members(days):
    return {(a['id'], day): a for day, record in days.items() for a in record['assignments']}


def group_assignments(assignments):
    groups = {}
    for assignment in assignments:
        key = assignment['group_name']
        if key not in groups:
            groups[key] = dict(name=key, mode=assignment['mode'], leader_id=assignment['leader_id'], members=[])
        groups[key]['members'].append(assignment)
    return list(groups.values())


def field_team(cur, day, ids):
    saved = team_days(cur, day, day + timedelta(days=1)).get(day.isoformat(), {})
    for group in group_assignments(saved.get('assignments', [])):
        if group['mode'] == 'offline' and group['leader_id'] and set(ids) == {p['id'] for p in group['members']}:
            drivers = require_field_driver(cur, ids)
            return dict(name=group['name'], leader_id=group['leader_id'], day=day.isoformat(),
                        revision=saved['revision'], members=[dict(p, has_driving_permit=p['id'] in drivers) for p in group['members']])
    raise ValueError('现场排班必须选择该日期已保存的完整外勤组，请先在人员档期安排分组。')


def move_student(people, before, student_id, leader_id):
    """Only students move; managers and the saved roster are never supplied by the client."""
    result = [dict(p) for p in before]
    person = next((p for p in result if p['id'] == student_id and p['position'] == '大学生'), None)
    eligible = next((p for p in people if p['id'] == student_id and p['available'] is True), None)
    if not person or not eligible:
        raise ValueError('只能移动今日有空且已分组的督导组组员。')
    if is_field_leader(person):
        raise ValueError('请使用带队人员调组功能调整外勤带队人。')
    leader = next((p for p in result if p['id'] == leader_id and is_field_leader(p)), None)
    if leader_id is not None and (not leader or not any(p['id']==leader_id and p['available'] is True for p in people)):
        raise ValueError('请选择已保存的外勤带队组或内勤视频组。')
    if person['leader_id'] == leader_id and person['mode'] == ('offline' if leader else 'online'):
        return result
    mode = 'offline' if leader else 'online'
    if change_modes(eligible) - {mode}:
        raise ScheduleConflict('该学生已有另一种巡检实绩，不能改到此组。')
    person.update(mode=mode, leader_id=leader_id, group_name=leader['group_name'] if leader else '内勤视频组')
    return result


def without_member(before, member_id):
    """A departing field leader dissolves their group; students return to video."""
    departing = next((p for p in before if p['id'] == member_id), None)
    result = []
    for person in before:
        if person['id'] == member_id:
            continue
        person = dict(person)
        if is_field_leader(departing) and person['mode'] == 'offline' and person['leader_id'] == member_id:
            person.update(mode='online', leader_id=None, group_name='内勤视频组')
        result.append(person)
    return result


def move_member(people, before, member_id, leader_id):
    """Apply a draft move using server-owned identities, including leader dissolution."""
    person = next((p for p in before if p['id'] == member_id), None)
    eligible = {p['id']: p for p in people if p.get('available') is True}
    if not person:
        return join_unassigned(people, before, member_id, leader_id)
    if member_id not in eligible:
        raise ValueError('只能调整今日有空且已参与方案的人员。')
    if person['position'] == '大学生' and not is_field_leader(person) and leader_id != member_id:
        return move_student(people, before, member_id, leader_id)
    if leader_id not in (None, member_id):
        raise ValueError('一个外勤组只能有一位督导组管理人员；督导组管理人员可移至内勤视频组或独立带队。'
                         if person['position'] == '管理人员' else '带队人员须先解散原组，再加入另一外勤组。')
    mode = 'online' if leader_id is None else 'offline'
    # Restoring a leader does not dissolve an already unchanged group.
    if (person['mode'], person['leader_id']) == (mode, leader_id):
        return [dict(p) for p in before]
    if leader_id == member_id and not can_lead(eligible[member_id]):
        raise ValueError('该人员未获得外勤带队资格。')
    result = without_member(before, member_id)
    result.append(dict(person, mode=mode, leader_id=leader_id,
                       group_name='内勤视频组' if leader_id is None else f"外勤{person['display_name']}组"))
    old = {p['id']: p for p in before}
    for changed in result:
        previous = old[changed['id']]
        if (previous['mode'], previous['leader_id']) != (changed['mode'], changed['leader_id']):
            source = eligible.get(changed['id'])
            if not source:
                raise ScheduleConflict('原组成员档期已变化，请重新载入方案。')
            if change_modes(source) - {changed['mode']}:
                raise ScheduleConflict('相关人员已有另一种巡检实绩，不能调整到此组。')
    return result


def adjust_members(people, assignments, moves):
    if not isinstance(moves, list) or len(moves) > 200:
        raise ValueError('方案调整数据不合法，请重新生成或载入。')
    for move in moves:
        if (not isinstance(move, dict) or set(move) != {'person_id', 'leader_id'}
                or type(move['person_id']) is not int or move['person_id'] < 1
                or (move['leader_id'] is not None and (type(move['leader_id']) is not int or move['leader_id'] < 1))):
            raise ValueError('方案中的人员或带队组不合法。')
        assignments = move_member(people, assignments, move['person_id'], move['leader_id'])
    return assignments


def validate_leader_modes(people, modes):
    leaders = {str(p['id']): p for p in people if can_lead(p)}
    if not isinstance(modes, dict) or set(modes) != leaders.keys():
        raise ValueError('有空的带队人员已变化或尚未分工，请重新载入并确认。')
    for uid, p in leaders.items():
        choices = ('offline', 'online', 'auto') if p['position'] == '大学生' else ('offline', 'online')
        if modes[uid] not in choices:
            raise ValueError('请选择有效的巡检分工。')


def propose_teams(people, before, manager_modes, seed, history=None):
    """Re-generate only undispatched people; dispatched teams remain intact."""
    validate_leader_modes(people, manager_modes)
    frozen = [dict(p) for p in before if p.get('dispatch_locked') or p.get('field_dispatched')]
    for p in frozen:
        uid = str(p['id'])
        expected = 'auto' if p['position'] == '大学生' and p['mode'] == 'offline' and not is_field_leader(p) else p['mode']
        if uid in manager_modes and manager_modes[uid] != expected:
            raise ScheduleConflict(f"{p['display_name']}已有今日站点派工，不能更换分工。")
    ids = {p['id'] for p in frozen}
    free = [p for p in people if p['id'] not in ids]
    choices = {str(p['id']): manager_modes[str(p['id'])] for p in free if can_lead(p)}
    assignments = frozen + random_teams(free, choices, seed, history)
    validate_driving_teams(people, assignments)
    return assignments


def dispatched_members(cur, day):
    """Video assignees and field leaders stay bound to existing station intent."""
    cur.execute("""SELECT DISTINCT c.inspector_ids,c.plan_team,c.mode,s.region,s.station_name
      FROM inspection_schedule_cells c JOIN stations s ON s.id=c.station_id
      WHERE scheduled_date=%s AND inspector_ids<>'[]'::jsonb
        AND ((c.mode='online' AND s.include_online_plan) OR (c.mode IN ('offline','annual') AND s.include_offline_plan))""",(day,))
    ids,leaders=set(),set()
    for row in cur.fetchall():
        if not roster_position(row,row['mode']): continue
        if row['mode'] == 'online': ids.update(row['inspector_ids'])
        team=row['plan_team']
        if team:
            leaders.add(team['leader_id'])
    return ids,leaders


def annotate_dispatch_locks(cur,day,groups, *, execution=None):
    _,leaders=dispatched_members(cur,day)
    execution = execution if execution is not None else execution_locks(cur, day)
    started = execution['field_leaders']
    for group in groups:
        field = group['mode'] == 'offline'
        assigned = field and group['leader_id'] in leaders
        locked = field and group['leader_id'] in started
        group['dispatch_locked']=locked
        group['has_dispatch']=assigned
        group['lock_reason']='派工后已有组员在分派站点登记对应巡检记录，组员已锁定。' if locked else ''
        for p in group['members']:
            p['field_dispatched'] = assigned
            p['dispatch_locked']=bool(locked or p['id'] in execution['video_members'])
            p['lock_reason'] = group['lock_reason'] if locked else (
                '派工后已在分派的视频任务站点登记对应巡检记录，不能调整人员或标记没空。'
                if p['id'] in execution['video_members'] else '')
    return groups


def validate_team_changes(cur,day,before,after):
    """Only executed field teams/video assignees are immutable; sync unstarted intent later."""
    execution = execution_locks(cur, day)
    started = execution['field_leaders']
    current={p['id']:p for p in before}
    proposed={p['id']:p for p in after}
    for group in group_assignments(before):
        if group['mode']=='offline' and group['leader_id'] in started:
            old={p['id'] for p in group['members']}
            new={p['id'] for p in after if p['mode']=='offline' and p['leader_id']==group['leader_id']}
            if old!=new:
                raise ScheduleConflict(f"{group['name']}派工后已有组员在分派站点登记巡检记录，不能调入或调出组员。")
    for uid in execution['video_members']:
        old=current.get(uid)
        new=proposed.get(uid)
        if old and (not new or (old['mode'],old['leader_id'])!=(new['mode'],new['leader_id'])):
            raise ScheduleConflict(f"{old['display_name']}派工后已登记对应的视频巡检记录，不能调整分组或标记没空。")


def adjust_preview(people, assignments, student_leaders):
    """Apply only student/leader choices to a server-rebuilt, verified preview."""
    if not isinstance(student_leaders, dict) or len(student_leaders) > len(people):
        raise ValueError('预览调组数据不合法，请重新预览。')
    for key, leader in sorted(student_leaders.items()):
        if not isinstance(key, str) or not key.isascii() or not key.isdecimal() or str(int(key)) != key:
            raise ValueError('预览中的学生编号不合法。')
        if leader is not None and (type(leader) is not int or leader < 1):
            raise ValueError('请选择外勤带队组或内勤视频组。')
        assignments = move_student(people, assignments, int(key), leader)
    validate_driving_teams(people, assignments)
    return assignments


def historical_field_balance(history, person_id):
    counts = (history or {}).get(person_id, {})
    return counts.get('offline', 0) - counts.get('online', 0)


def random_teams(people, manager_modes, seed, history=None):
    """Balance field and video staffing, preferring at least three in each field team."""
    validate_leader_modes(people, manager_modes)
    students = [p for p in people if p['position'] == '大学生'
                and manager_modes.get(str(p['id']), 'auto') == 'auto']
    rng = random.Random(seed)
    result, leaders = [], []
    for p in people:
        mode = manager_modes.get(str(p['id']), 'auto')
        if mode == 'auto':
            continue
        locked = change_modes(p) | (set(p.get('station_modes', [])) if 'execution_modes' not in p else set())
        if locked - {mode}:
            raise ValueError(f"{p['display_name']}已有另一种站点排班或巡检实绩，不能更换检查方式。")
        if mode == 'offline': leaders.append(p)
        result.append(dict(id=p['id'], display_name=p['display_name'], position=p['position'], mode=mode,
                           has_driving_permit=p.get('has_driving_permit') is True,
                           leader_id=p['id'] if mode == 'offline' else None,
                           group_name=f"外勤{p['display_name']}组" if mode == 'offline' else '内勤视频组'))
    rng.shuffle(students)
    fixed, flexible = defaultdict(list), []
    for p in students:
        modes = change_modes(p) | (set(p.get('station_modes', [])) if 'execution_modes' not in p else set())
        if len(modes) > 1:
            raise ValueError(f"{p['display_name']}当日已有混合巡检记录，请先核对，不能自动安排。")
        if modes: fixed[next(iter(modes))].append(p)
        else: flexible.append(p)
    if not leaders and fixed['offline']:
        raise ValueError('已有现场安排的督导组组员需要至少一位具备资格的现场带队人员。')
    # Start shuffled and keep seed-stable ties, favouring licensed people on equal history.
    flexible.sort(key=lambda p: (historical_field_balance(history, p['id']),
                                 p.get('has_driving_permit') is not True))
    drivers = [p for p in flexible if p.get('has_driving_permit') is True]
    fixed_drivers = sum(p.get('has_driving_permit') is True for p in fixed['offline'])
    minimum = sum(p.get('has_driving_permit') is not True for p in leaders)
    if len(drivers) + fixed_drivers < minimum:
        raise ValueError(f'现场带队分工需要至少{minimum}名持准驾证的督导组组员，目前可安排现场的仅{len(drivers)+fixed_drivers}名。请维护准驾证资料或调整带队人员分工。')
    selected_drivers = drivers[:max(0, minimum - fixed_drivers)]
    # Roughly half of the students rotate into field unless team coverage or locked duties need more.
    target = min(len(students) - len(fixed['online']), max(
        (len(students)+1)//2, len(leaders)*(FIELD_TEAM_TARGET-1),
        len(fixed['offline'])+len(selected_drivers),
    )) if leaders else 0
    remaining = [p for p in flexible if p not in selected_drivers]
    take = target - len(fixed['offline']) - len(selected_drivers)
    field_students = fixed['offline'] + selected_drivers + remaining[:take]
    video_students = fixed['online'] + remaining[take:]
    rng.shuffle(leaders)
    sizes = {p['id']: 0 for p in leaders}
    driver_counts = {p['id']: int(p.get('has_driving_permit') is True) for p in leaders}
    field_students.sort(key=lambda p: p.get('has_driving_permit') is not True)
    for p in field_students:
        licensed = p.get('has_driving_permit') is True
        leader = min(leaders, key=lambda lead: (min(driver_counts[lead['id']], 2) if licensed else 2,
                                             sizes[lead['id']]))
        sizes[leader['id']] += 1
        driver_counts[leader['id']] += int(licensed)
        result.append(dict(id=p['id'], display_name=p['display_name'], position=p['position'], mode='offline',
                           has_driving_permit=licensed,
                           leader_id=leader['id'], group_name=f"外勤{leader['display_name']}组"))
    for p in video_students:
        result.append(dict(id=p['id'], display_name=p['display_name'], position=p['position'], mode='online',
                           has_driving_permit=p.get('has_driving_permit') is True,
                           leader_id=None, group_name='内勤视频组'))
    validate_driving_teams(people, result)
    return result


def save_teams(cur, actor, day, assignments, before):
    assignments, before = clean_assignments(assignments), clean_assignments(before)
    cur.execute('''INSERT INTO staff_daily_teams(day,assignments,revision,updated_by) VALUES(%s,%s,1,%s)
      ON CONFLICT(day) DO UPDATE SET assignments=EXCLUDED.assignments,revision=staff_daily_teams.revision+1,
        updated_by=EXCLUDED.updated_by,updated_at=CURRENT_TIMESTAMP RETURNING revision''',
                (day, json.dumps(assignments, ensure_ascii=False), actor['id']))
    revision = cur.fetchone()['revision']
    cur.execute('''INSERT INTO staff_daily_team_events(day,before_value,after_value,actor_id,actor_name)
      VALUES(%s,%s,%s,%s,%s)''', (day, json.dumps(before, ensure_ascii=False), json.dumps(assignments, ensure_ascii=False),
        actor['id'], actor.get('real_name') or actor.get('username') or str(actor['id'])))
    return revision
