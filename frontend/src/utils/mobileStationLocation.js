import axios from 'axios'
import { createStationLocator, nearestStation } from './stationProximity.js'

// Page-local cache: neither device coordinates nor the catalogue cross accounts.
export function createMobileStationLocator() {
  let locator, references, expires = 0
  async function loadReferences(signal) {
    if (references && Date.now() < expires) return references
    const { data } = await axios.get('/api/inspection-station-locations', { signal, timeout: 6500 })
    if (!Array.isArray(data)) throw new Error('站点定位参考不可用')
    references = data
    expires = Date.now() + 300000
    return data
  }
  function readFix(signal, retry) {
    locator ??= createStationLocator({
      geolocation: navigator.geolocation, permissions: navigator.permissions,
      secure: window.isSecureContext, loadReferences,
    })
    return locator(signal, retry)
  }
  async function findNearest(signal, retry = false) {
    if (!window.matchMedia('(max-width: 768px)').matches) return {}
    if (retry) expires = 0
    try {
      const fix = await readFix(signal, retry)
      if (fix.denied) return { reason: '未获定位授权' }
      if (fix.kind === 'uncertain') return { reason: '定位精度不足或已过期' }
      if (fix.kind !== 'located') return { reason: '未获取定位' }
      const match = nearestStation(fix)
      return match ? { match } : { reason: '定位附近未匹配到唯一站点' }
    } catch (error) {
      if (error?.code === 1) return { reason: '未获定位授权' }
      if (error?.code === 3) return { reason: '定位超时' }
      return { reason: '定位暂不可用' }
    }
  }
  return { readFix, findNearest }
}
