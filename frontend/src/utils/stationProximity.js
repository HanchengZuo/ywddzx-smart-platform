import { stationCoordinates } from './schedulingCoverage.js'

export const STATION_REMINDER_METERS = 1000
const MAX_ACCURACY_METERS = 300
const MAX_FIX_AGE_MS = 15000

function reliableFix(position) {
  const accuracy = position?.coords?.accuracy
  const timestamp = position?.timestamp
  return Number.isFinite(accuracy) && accuracy > 0 && accuracy <= MAX_ACCURACY_METERS &&
    (timestamp == null || (Number.isFinite(timestamp) && Math.abs(Date.now() - timestamp) <= MAX_FIX_AGE_MS))
}

export function distanceMeters(a, b) {
  const rad = value => value * Math.PI / 180
  const dlat = rad(b[1] - a[1]), dlng = rad(b[0] - a[0])
  const h = Math.sin(dlat / 2) ** 2 + Math.cos(rad(a[1])) * Math.cos(rad(b[1])) * Math.sin(dlng / 2) ** 2
  return 6371008.8 * 2 * Math.asin(Math.sqrt(Math.min(1, Math.max(0, h))))
}

export function proximityResult(station, position, coordinates) {
  const target = stationCoordinates(station || {})
  if (!target) return { kind: 'unavailable' }
  if (!reliableFix(position)) return { kind: 'uncertain' }
  const point = stationCoordinates({ longitude: coordinates?.[0], latitude: coordinates?.[1] })
  if (!point) throw new Error('坐标转换失败，暂时无法核对距离。')
  const distance = distanceMeters(target, point)
  const { accuracy } = position.coords
  // An accuracy circle intersecting the station radius is not evidence of being outside.
  const kind = distance - accuracy > STATION_REMINDER_METERS ? 'outside'
    : distance + accuracy <= STATION_REMINDER_METERS ? 'near' : 'uncertain'
  return { kind, distance, accuracy }
}

export function nearestStation(fix) {
  if (fix?.kind !== 'located' || !reliableFix(fix.position)) return null
  const { accuracy } = fix.position.coords
  const candidates = fix.stations.flatMap(station => {
    const point = stationCoordinates(station)
    return point ? [{ station, distance: distanceMeters(point, fix.point) }] : []
  }).sort((a, b) => a.distance - b.distance)
  const [first, second] = candidates
  // Automatic selection requires better evidence than a 1 km submission reminder.
  if (!first || first.distance + accuracy > 300) return null
  if (second && second.distance - first.distance <= Math.max(50, 2 * accuracy)) return null
  return first
}

export async function checkStationProximity(station, options) {
  if (!station?.id || !stationCoordinates(station)) return { kind: 'unavailable' }
  const fix = options.readFix ? await options.readFix(options.signal, options.retry) : await readPosition(options)
  if (fix.kind !== 'located') return fix
  const reference = fix.stations.find(item => String(item.id) === String(station.id))
  return proximityResult(reference, fix.position, fix.point)
}

// Only the prompt marker survives navigation. Share a recent fix in memory.
export function createStationLocator(dependencies) {
  const key = 'station-location-asked'
  let pending, cached, asked = false
  try { asked = sessionStorage.getItem(key) === '1' } catch { /* Storage may be blocked. */ }
  return (signal, retry = false) => {
    if (pending && !pending.signal?.aborted) return pending.promise
    const request = { signal }
    pending = request
    request.promise = readPosition({
      ...dependencies, signal,
      authorize(state) {
        if (state !== 'granted' && asked && !retry) return false
        asked = true
        try { sessionStorage.setItem(key, '1') } catch { /* Keep the in-memory guard. */ }
        return true
      },
      recent: () => !retry && cached && Date.now() - cached.time <= MAX_FIX_AGE_MS &&
        reliableFix(cached.fix.position) ? cached.fix : null,
    }).then(fix => {
      if (!signal?.aborted && fix.kind === 'located' && fix !== cached?.fix) cached = { fix, time: Date.now() }
      return fix
    }).finally(() => { if (pending === request) pending = null })
    return request.promise
  }
}

// Only compare browser coordinates with calibrated GPS references, never map pins.
async function readPosition({ geolocation, permissions, secure, loadReferences, signal, authorize, recent }) {
  if (!secure) throw new Error('当前连接不支持安全定位，请使用 HTTPS；仍可继续提交。')
  if (!geolocation) throw new Error('当前浏览器不支持定位，请核对站点后继续。')
  let timer, cancel, ended = false
  const deadline = new Promise((_, reject) => {
    timer = setTimeout(() => reject({ code: 3 }), 10000)
    cancel = () => reject(new Error('定位核对已取消。'))
    signal?.addEventListener('abort', cancel, { once: true })
  })
  const check = async () => {
    if (ended || signal?.aborted) throw new Error('定位核对已取消。')
    let permission
    if (permissions?.query) {
      try { permission = await permissions.query({ name: 'geolocation' }) }
      catch { /* Some embedded browsers only support getCurrentPosition. */ }
      if (ended || signal?.aborted) throw new Error('定位核对已取消。')
      if (permission?.state === 'denied') return { kind: 'unavailable', denied: true }
    }
    const fix = recent?.()
    if (fix) return fix
    if (authorize && !authorize(permission?.state)) return { kind: 'unavailable' }
    const position = await new Promise((resolve, reject) => geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true, timeout: 8000, maximumAge: 0,
    }))
    if (ended || signal?.aborted) throw new Error('定位核对已取消。')
    const point = stationCoordinates(position.coords)
    if (!point) throw new Error('设备返回的位置无效，请核对站点后继续。')
    if (!reliableFix(position)) return { kind: 'uncertain' }
    const rows = await loadReferences(signal)
    if (ended || signal?.aborted) throw new Error('定位核对已取消。')
    const stations = rows.map(({ id, station_name, gps_longitude, gps_latitude }) => ({
      id, station_name, longitude: gps_longitude, latitude: gps_latitude,
    }))
    return { kind: 'located', position, point, stations }
  }
  try { return await Promise.race([check(), deadline]) }
  finally { ended = true; clearTimeout(timer); signal?.removeEventListener('abort', cancel) }
}
