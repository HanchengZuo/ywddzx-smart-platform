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

export function proximityResult(station, position, converted) {
  const target = stationCoordinates(station || {})
  if (!target) return { kind: 'unavailable' }
  if (!reliableFix(position)) return { kind: 'uncertain' }
  const point = stationCoordinates({ longitude: converted?.[0], latitude: converted?.[1] })
  if (!point) throw new Error('坐标转换失败，暂时无法核对距离。')
  const distance = distanceMeters(target, point)
  const { accuracy } = position.coords
  // An accuracy circle intersecting the station radius is not evidence of being outside.
  const kind = distance - accuracy > STATION_REMINDER_METERS ? 'outside'
    : distance + accuracy <= STATION_REMINDER_METERS ? 'near' : 'uncertain'
  return { kind, distance, accuracy }
}

// Browser coordinates are WGS84; station map coordinates are GCJ-02. Never
// compare them directly. Use the existing AMap SDK's official conversion.
export async function checkStationProximity(station, { geolocation, permissions, secure, loadMap, signal }) {
  if (!stationCoordinates(station || {})) return proximityResult(station)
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
    if (permissions?.query) {
      // Re-query per submission so granting permission in settings takes effect immediately.
      let permission
      try { permission = await permissions.query({ name: 'geolocation' }) }
      catch { /* Some embedded browsers only support getCurrentPosition. */ }
      if (ended || signal?.aborted) throw new Error('定位核对已取消。')
      if (permission?.state === 'denied') return { kind: 'unavailable' }
    }
    const position = await new Promise((resolve, reject) => geolocation.getCurrentPosition(resolve, reject, {
      enableHighAccuracy: true, timeout: 8000, maximumAge: 0,
    }))
    if (ended || signal?.aborted) throw new Error('定位核对已取消。')
    if (!stationCoordinates(position.coords)) throw new Error('设备返回的位置无效，请核对站点后继续。')
    if (!reliableFix(position)) return { kind: 'uncertain' }
    const map = await loadMap()
    if (ended || signal?.aborted) throw new Error('定位核对已取消。')
    const converted = await new Promise((resolve, reject) => map.convertFrom(
      [position.coords.longitude, position.coords.latitude], 'gps', (status, result) => {
        const point = result?.locations?.[0]
        if (status !== 'complete' || !point) return reject(new Error('地图坐标转换暂不可用。'))
        try { resolve([point.getLng(), point.getLat()]) }
        catch (error) { reject(error) }
      },
    ))
    return proximityResult(station, position, converted)
  }
  try { return await Promise.race([check(), deadline]) }
  finally { ended = true; clearTimeout(timer); signal?.removeEventListener('abort', cancel) }
}
