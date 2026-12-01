"""Compact field dispatch using only the published, symmetric road estimates."""
from collections import Counter
from fractions import Fraction
import hashlib
import json

from schedule_routes import coordinate, regional_targets
from schedule_common import ScheduleConflict

ALGORITHM = 'compact-driving-v2'
MAX_SECONDS = 30 * 60
MAX_METERS = 30_000


class DrivingPlanNeeded(Exception):
    def __init__(self, request):
        self.request = request


def driving_request(stations, team_count, quota, coverage, required_ids, capacities, *,
                    metering_limits=None, anchors=None):
    def pack(s):
        point = coordinate(s)
        return dict(station_id=s['station_id'], region=s.get('region', ''),
                    covered=bool(s.get('covered')), ordinary=s.get('ordinary', True),
                    point=list(point) if point else None)

    candidates = [pack(s) for s in sorted(stations, key=lambda s: s['station_id']) if coordinate(s)]
    required_ids = sorted(required_ids)
    limits = metering_limits if metering_limits is not None else Counter(
        s['region'] for s in candidates if s['station_id'] in required_ids)
    return dict(stations=candidates, team_count=team_count, quota=quota, capacities=capacities,
                coverage=coverage, required_ids=required_ids, metering_limits=dict(limits),
                anchors=[[pack(s) for s in group] for group in anchors] if anchors is not None else [[] for _ in capacities],
                algorithm=ALGORITHM, max_seconds=MAX_SECONDS, max_meters=MAX_METERS)


def request_key(request):
    return hashlib.sha256(json.dumps(request, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def resolve_driving_plan(request, prepared):
    if prepared is None:
        raise DrivingPlanNeeded(request)
    if prepared['request_key'] != request_key(request):
        raise ScheduleConflict('站点、坐标、片区目标、人员容量或路线算法已变化，请重新计算智能方案。')
    return prepared


def driving_groups(request, matrix, *, trace=None):
    """Try several deterministic greedy starts; never relax the road limits to fill a team."""
    by_id = {s['station_id']: s for s in request['stations']}
    capacities = request['capacities']
    fixed = [tuple(s['station_id'] for s in group) for group in request['anchors']]
    usable_fixed = {s['station_id'] for group in request['anchors'] for s in group if s['point']}
    priority = set(request['required_ids'])
    limits = request['metering_limits']
    max_seconds, max_meters = request['max_seconds'], request['max_meters']
    ids = sorted(set(by_id) | usable_fixed) if capacities and by_id else []
    edges, nearby = {}, {sid: {} for sid in ids}
    pair_stats = Counter()
    for i, a in enumerate(ids):
        matrix.incoming(a, ids[i + 1:])
        for b in ids[i + 1:]:
            edge = matrix.edge(a, b)
            if edge is not None:
                score = (edge['seconds'], edge['meters'])
                edges[a, b] = score
                if score[0] <= max_seconds and score[1] <= max_meters:
                    nearby[a][b] = nearby[b][a] = score
            if a in by_id and b in by_id:
                reason = ('unreachable_pairs' if edge is None else 'eligible_pairs' if b in nearby[a] else 'over_limit_pairs')
                pair_stats[reason] += 1

    bucket = {sid: (s['region'], s['covered']) for sid, s in by_id.items()}
    coverage = {r['region']: r for r in request['coverage']}
    base = {r: Fraction(v['checked'] + v['reserved'], max(1, v['total'])) for r, v in coverage.items()}
    eligible_metering = Counter(bucket[sid][0] for sid in priority if sid in bucket)
    metering_target = min(sum(capacities), sum(min(limits.get(r, 0), n) for r, n in eligible_metering.items()))
    neighbor_order = {sid: sorted(nearby[sid], key=lambda other: (*nearby[sid][other], other)) for sid in by_id if sid in nearby}

    def solve(order, compact_first):
        groups = [list(group) for group in fixed]
        added = [[] for _ in capacities]
        left = set(by_id)
        filled, metering = Counter(), Counter()
        metering_ids = set()
        targets = Counter()
        for want_metering in (True, False):
            if not want_metering:
                precovered = Counter(bucket[sid][0] for sid in metering_ids if not bucket[sid][1])
                coverage_after_metering = [dict(r, reserved=r['reserved'] + precovered[r['region']])
                                           for r in request['coverage']]
                targets, _ = regional_targets([s for sid, s in by_id.items() if sid in left and s['ordinary']],
                                              sum(capacities) - len(metering_ids), coverage_after_metering)
                filled.clear()
            for _ in range(max(capacities, default=0)):
                changed = False
                # Pay attention to started and already seeded groups before opening new ones.
                for index in sorted(order, key=lambda i: not groups[i]):
                    group = groups[index]
                    if len(added[index]) >= capacities[index] or any(sid not in nearby for sid in group):
                        continue
                    choices = [sid for sid in (nearby[group[0]] if group else by_id) if sid in left
                               and all(other in nearby[sid] for other in group)
                               and ((sid in priority and metering[bucket[sid][0]] < limits.get(bucket[sid][0], 0))
                                    if want_metering else by_id[sid]['ordinary'])]
                    if not choices:
                        continue
                    choice_set = set(choices) if group else left

                    def rank(sid):
                        region, covered = bucket[sid]
                        need = (filled[bucket[sid]] >= targets[bucket[sid]], covered, base.get(region, 0))
                        if group:
                            road = (min(nearby[sid][other][0] for other in group),
                                    sum(nearby[sid][other][0] for other in group),
                                    sum(nearby[sid][other][1] for other in group))
                        else:
                            # Prefer seeds with nearby companions rather than the lowest station ID.
                            room = capacities[index] - 1
                            companions = []
                            if room:
                                for other in neighbor_order[sid]:
                                    if other in choice_set:
                                        companions.append(nearby[sid][other])
                                        if len(companions) == room:
                                            break
                            road = (-len(companions), sum(s for s, _ in companions), sum(m for _, m in companions))
                        fair = Fraction(metering[region], max(1, limits.get(region, 0)))
                        return ((fair,) if want_metering else ()) + (road + need if compact_first else need + road) + (sid,)

                    sid = min(choices, key=rank)
                    region, _ = bucket[sid]
                    if want_metering:
                        metering[region] += 1
                        metering_ids.add(sid)
                    left.remove(sid)
                    group.append(sid)
                    added[index].append(sid)
                    filled[bucket[sid]] += 1
                    changed = True
                if not changed:
                    break
        return added, metering_ids, filled, targets

    def plan_score(plan):
        added, metering_ids, filled, targets = plan
        eligible_edges = [
            edges[tuple(sorted((a, b)))]
            for i, group in enumerate(added) for pos, a in enumerate(group)
            for b in (*fixed[i], *group[pos + 1:])
        ]
        deficit = sum(max(0, count - filled[key]) for key, count in targets.items())
        return (-len(metering_ids), -sum(map(len, added)), deficit,
                max((s for s, _ in eligible_edges), default=0),
                sum(s for s, _ in eligible_edges), sum(m for _, m in eligible_edges))

    order = list(range(len(capacities)))
    added, metering_ids, _, targets = min((solve(indices, compact) for indices in (order, order[::-1])
                                         for compact in (False, True)), key=plan_score)
    if trace is not None:
        unused = {sid for sid, s in by_id.items() if s['ordinary']}.difference(sid for group in added for sid in group)
        teams = []
        for i, count in enumerate(capacities):
            ids_in_group = [*fixed[i], *added[i]]
            remaining = count - len(added[i])
            blocked = sum(not all(other in nearby.get(sid, {}) for other in ids_in_group) for sid in unused)
            reason = (None if not remaining else 'missing_anchor' if any(sid not in usable_fixed for sid in fixed[i])
                      else 'road_limit' if unused and blocked == len(unused) else 'candidate_supply')
            teams.append(dict(selected=len(added[i]), remaining=remaining, blocked_candidates=blocked, reason=reason))
        trace.update(algorithm=request['algorithm'], candidate_count=len(by_id), field_slots=sum(capacities),
                     field_team_count=len(capacities), protected_stations=sum(map(len, fixed)),
                     metering_target=metering_target, metering_selected=len(metering_ids),
                     ordinary_targets=[dict(region=r, covered=c, count=n) for (r, c), n in targets.items()],
                     max_seconds=max_seconds, max_meters=max_meters,
                     trials=4 if capacities and by_id else 0, teams=teams,
                     **{key: pair_stats[key] for key in ('eligible_pairs', 'over_limit_pairs', 'unreachable_pairs')})
    result = []
    for index, group in enumerate(added):
        if not group:
            continue
        # Existing assignments are immutable. Their old legs may themselves exceed current limits.
        ordered = shortest_order([*fixed[index], *group], matrix)
        legs = [dict(origin_id=a, destination_id=b, **matrix.edge(a, b))
                for a, b in zip(ordered, ordered[1:])]
        result.append(dict(team_index=index, station_ids=[sid for sid in ordered if sid in group],
                           route_station_ids=ordered, protected_ids=list(fixed[index]),
                           metering_ids=sorted(metering_ids.intersection(group)),
                           seconds=sum(e['seconds'] for e in legs), meters=sum(e['meters'] for e in legs), legs=legs))
    return result


def shortest_order(group, matrix):
    """Exact least-time open path for at most ten stations; no office detour."""
    if len(group) < 2:
        return list(group)
    ids = sorted(group)
    edges = {(i, j): matrix.edge(a, b) for i, a in enumerate(ids) for j, b in enumerate(ids) if i != j}
    states = {(1 << i, i): (0, 0, (sid,)) for i, sid in enumerate(ids)}
    for mask in range(1, 1 << len(ids)):
        for last in range(len(ids)):
            current = states.get((mask, last))
            if current is None:
                continue
            for nxt, sid in enumerate(ids):
                if mask & (1 << nxt) or (edge := edges.get((last, nxt))) is None:
                    continue
                score = (current[0] + edge['seconds'], current[1] + edge['meters'], current[2] + (sid,))
                key = (mask | (1 << nxt), nxt)
                if key not in states or score < states[key]:
                    states[key] = score
    choices = [value for (mask, _), value in states.items() if mask == (1 << len(ids)) - 1]
    if not choices:
        raise matrix.unavailable('所选站点之间无连续驾车路线，请核对坐标或手动排班。')
    return list(min(choices)[2])
