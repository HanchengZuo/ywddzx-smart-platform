"""Calibrate the station catalogue, never a user's live position."""
import fcntl
import json
import logging
import math
import os
from pathlib import Path
from time import monotonic, sleep, time
from urllib.parse import urlencode
from urllib.request import urlopen

from schedule_routes import coordinate


_catalogue = Path(__file__).parent / 'storage' / '.station-gps-v1.json'


def _convert(points, timeout):
    key = os.getenv('AMAP_WEB_SERVICE_KEY') or os.getenv('AMAP_KEY')
    if not key:
        raise ValueError('AMap not configured')
    locations = '|'.join(f'{lng:.6f},{lat:.6f}' for lng, lat in points)
    url = 'https://restapi.amap.com/v3/assistant/coordinate/convert?' + urlencode(
        dict(key=key, locations=locations, coordsys='gps'))
    with urlopen(url, timeout=timeout) as response:
        data = json.loads(response.read(16384))
    if 'QPS' in str(data.get('info')):
        raise BlockingIOError('AMap rate limit')
    if data.get('status') != '1':
        raise ValueError('AMap conversion failed')
    result = [coordinate(value.split(',')) for value in data['locations'].split(';')]
    if len(result) != len(points) or not all(result):
        raise ValueError('Invalid station reference batch')
    return result


def _calibrate(points):
    # Sample AMap's local GPS -> GCJ-02 displacement close to each Shanghai
    # forecourt. The rough offset only chooses the probe, not the final pin.
    deadline = monotonic() + 5
    result = {}
    for start in range(0, len(points), 40):
        batch = points[start:start + 40]
        probes = [(round(x - .0045, 6), round(y + .002, 6)) for x, y in batch]
        # Space out the 40-point batches; other services share this API key.
        if start:
            sleep(.55)
        for attempt in range(2):
            remaining = deadline - monotonic()
            if remaining <= 0:
                raise TimeoutError()
            try:
                mapped = _convert(probes, min(2, remaining))
                break
            except BlockingIOError:
                if attempt or remaining < 1.2:
                    raise
                sleep(1)
        for (x, y), (a, b), (u, v) in zip(batch, probes, mapped):
            if not .001 < math.hypot(u - a, v - b) < .01:
                raise ValueError('Unexpected coordinate displacement')
            result[x, y] = (round(a + x - u, 6), round(b + y - v, 6))
    return result


def _references(points):
    # All Gunicorn workers share the same lock and cached catalogue. Key by
    # source coordinates so corrections take effect without a server restart.
    with _catalogue.open('a+') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        file.seek(0)
        try:
            data = json.load(file)
            cache = {tuple(pin): tuple(gps) for pin, gps in data['points']
                     if coordinate(pin) and coordinate(gps)}
            retry_after = float(data['retry_after'])
        except (KeyError, ValueError, TypeError):
            cache, retry_after = {}, 0
        missing = [p for p in points if p not in cache]
        if not missing:
            return cache
        if time() < retry_after:
            return None
        try:
            cache.update(_calibrate(missing))
            retry_after = 0
        except Exception as error:
            # Transport exceptions can contain the Web Service key.
            logging.warning('Station calibration failed (%s)', type(error).__name__)
            retry_after = time() + 60
        if len(cache) > 1024:
            cache = {p: cache[p] for p in points if p in cache}
        file.seek(0)
        file.truncate()
        json.dump(dict(points=list(cache.items()), retry_after=retry_after), file)
        return None if retry_after else cache


def station_references(stations):
    entries = [(s, coordinate(s)) for s in stations]
    try:
        cache = _references(dict.fromkeys(p for _, p in entries if p))
    except OSError:
        logging.warning('Station reference cache unavailable')
        return None
    if cache is None:
        return None
    return [dict(id=s['id'], station_name=s['station_name'],
                 gps_longitude=cache[p][0], gps_latitude=cache[p][1])
            for s, p in entries if p]
