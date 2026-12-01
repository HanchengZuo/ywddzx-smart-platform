"""Validate a reviewed coordinate change set; never auto-adopt a POI search result."""
import re

from driving_errors import DrivingUnavailable
from driving_matrix import point


def reviewed_snapshot(stations, invalid, review):
    if not isinstance(review, list) or not review:
        raise DrivingUnavailable('未提供已核准的站点坐标变更。')
    valid = {s['station_id']: s for s in stations}
    invalid = {s['station_id']: s for s in invalid}
    changes = {}
    used_pois = set()
    for entry in review:
        if not isinstance(entry, dict):
            raise DrivingUnavailable('坐标核准记录格式不正确。')
        sid = entry.get('station_id')
        poi = entry.get('poi_id')
        if (type(sid) is not int or sid in changes or not isinstance(poi, str)
                or not re.fullmatch(r'[A-Za-z0-9]{6,32}', poi) or poi in used_pois):
            raise DrivingUnavailable('站点或高德地点标识缺失、重复或不正确。')
        station = valid.get(sid) or invalid.get(sid)
        if (not station or entry.get('station_name') != station['station_name']
                or 'before' not in entry or entry['before'] != station.get('point')):
            raise DrivingUnavailable('站点名称或坐标已变化，请重新核对后再提交。')
        after = entry.get('after')
        after = point(after.split(',')) if isinstance(after, str) else None
        if not after or after == station.get('point'):
            raise DrivingUnavailable('核准坐标不合法或没有变化。')
        valid[sid] = dict(station, point=after)
        invalid.pop(sid, None)
        changes[sid] = after
        used_pois.add(poi)
    positions = {}
    for station in valid.values():
        positions.setdefault(station['point'], []).append(station['station_id'])
    if any(len(positions[after]) > 1 for after in changes.values()):
        raise DrivingUnavailable('核准坐标与其他站点重合，请先核对是否误选了同一个地点。')
    return sorted(valid.values(), key=lambda s: s['station_id']), list(invalid.values()), changes
