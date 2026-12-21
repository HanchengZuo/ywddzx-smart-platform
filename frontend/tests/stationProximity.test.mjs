import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'
import { parse, compileScript, compileTemplate, compileStyle } from '@vue/compiler-sfc'
import { checkStationProximity, createStationLocator, nearestStation, proximityResult, distanceMeters } from '../src/utils/stationProximity.js'

const station = { longitude: 121.5, latitude: 31.2 }
const position = { coords: { longitude: 121.4955, latitude: 31.202, accuracy: 15 } }
const dependencies = (extra = {}) => ({ secure: true,
  geolocation: { getCurrentPosition: resolve => resolve(position) },
  loadMap: async () => ({ convertFrom(points, type, callback) {
    assert.deepEqual(points, [121.4955, 31.202]); assert.equal(type, 'gps')
    callback('complete', { locations: [{ getLng: () => 121.5, getLat: () => 31.2 }] })
  } }), ...extra })

test('automatic selection uses converted coordinates and skips ambiguous, distant and inaccurate fixes', async () => {
  const fix = await createStationLocator(dependencies())()
  const other = { longitude: 121.4955, latitude: 31.202 }
  assert.deepEqual(nearestStation([{}, other, station], fix), { station, distance: 0 })
  assert.equal(nearestStation([other], fix), null)
  assert.equal(nearestStation([station, { ...station, latitude: 31.2003 }], fix), null)
  assert.equal(nearestStation([station], { ...fix, position: { coords: { accuracy: 320 } } }), null)
  assert.equal(nearestStation([station], { ...fix, position: { ...position, timestamp: Date.now() - 16000 } }), null)
  assert.equal(nearestStation([station], { kind: 'unavailable' }), null)
})

test('registration and submission share a fix, but explicit retries and expired fixes refresh it', async t => {
  t.mock.timers.enable({ apis: ['Date'], now: 50000 })
  let calls = 0
  const readFix = createStationLocator(dependencies({
    permissions: { query: async () => ({ state: 'granted' }) },
    geolocation: { getCurrentPosition(resolve) { calls++; resolve({ ...position, timestamp: Date.now() }) } },
  }))
  const [fix, check] = await Promise.all([readFix(), checkStationProximity(station, { readFix })])
  assert.equal(nearestStation([station], fix).station, station)
  assert.equal(check.kind, 'near')
  await checkStationProximity(station, { readFix })
  assert.equal(calls, 1)
  await readFix(undefined, true)
  assert.equal(calls, 2)
  t.mock.timers.tick(16000)
  await readFix()
  assert.equal(calls, 3)
})

test('prompt is not repeated on submission or navigation; settings grant and manual retry still work', async t => {
  const storage = new Map()
  globalThis.sessionStorage = { getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value) }
  t.after(() => { delete globalThis.sessionStorage })
  let calls = 0, state = 'prompt'
  const deps = dependencies({
    permissions: { query: async () => ({ state }) },
    geolocation: { getCurrentPosition(resolve, reject) {
      calls++
      if (state === 'granted') resolve(position)
      else reject({ code: 1 })
    } },
  })
  const first = createStationLocator(deps)
  await assert.rejects(first(), error => error.code === 1)
  assert.equal((await checkStationProximity(station, { readFix: first })).kind, 'unavailable')
  const next = createStationLocator(deps)
  assert.equal((await next()).kind, 'unavailable')
  assert.equal(calls, 1)
  await assert.rejects(next(undefined, true), error => error.code === 1)
  state = 'granted'
  assert.equal((await next()).kind, 'located')
  state = 'denied'
  assert.equal((await next()).kind, 'unavailable')
  assert.equal(calls, 3)
  assert.deepEqual([...storage.values()], ['1'])
})

test('distance handles same location and known latitude offset with a one-kilometre boundary', () => {
  assert.equal(distanceMeters([121.5, 31.2], [121.5, 31.2]), 0)
  assert.ok(Math.abs(distanceMeters([121.5, 31.2], [121.5, 31.21]) - 1111.95) < 1)
  assert.equal(proximityResult(station, position, [121.5, 31.2]).kind, 'near')
  assert.equal(proximityResult(station, position, [121.5, 31.21]).kind, 'outside')
  assert.equal(proximityResult(station, position, [121.5, 31.20899]).kind, 'uncertain', 'accuracy overlaps boundary')
  assert.equal(proximityResult(station, position, [121.5, 31.20905]).kind, 'uncertain', 'just outside but within error')
  assert.equal(proximityResult(station, { coords: { accuracy: 120 } }, [121.5, 31.21]).kind, 'uncertain')
})

test('poor or invalid accuracy cannot trigger a distance warning, even far away', () => {
  for (const accuracy of [301, null, undefined, NaN, -1, 0]) {
    assert.equal(proximityResult(station, { coords: { accuracy } }, [121.5, 31.2]).kind, 'uncertain')
    assert.equal(proximityResult(station, { coords: { accuracy } }, [121.5, 31.4]).kind, 'uncertain')
  }
})

test('stale or coarse positions are discarded before sending any coordinates for conversion', async () => {
  for (const fix of [{ ...position, timestamp:Date.now() - 60000 }, { coords:{ ...position.coords, accuracy:1000 } }]) {
    const result = await checkStationProximity(station, dependencies({
      geolocation:{ getCurrentPosition: resolve => resolve(fix) },
      loadMap: () => assert.fail('no map'),
    }))
    assert.equal(result.kind, 'uncertain')
  }
})

test('denied permission skips GPS, prompt is retryable on later submissions and grant is detected', async () => {
  let state = 'denied', requests = 0
  const deps = dependencies({
    permissions: { query: async ({name}) => { assert.equal(name, 'geolocation'); return { state } } },
    geolocation: { getCurrentPosition(resolve, reject) {
      requests++
      if (state === 'prompt') reject({code:1})
      else resolve(position)
    } },
  })
  assert.equal((await checkStationProximity(station, deps)).kind, 'unavailable')
  assert.equal(requests, 0)
  state = 'prompt'
  for (let i = 0; i < 2; i++) await assert.rejects(checkStationProximity(station, deps), error => error.code === 1)
  state = 'granted'
  assert.equal((await checkStationProximity(station, deps)).kind, 'near')
  deps.permissions.query = async () => { throw new TypeError('unsupported') }
  assert.equal((await checkStationProximity(station, deps)).kind, 'near')
  assert.equal(requests, 4)
})

test('actual check uses official converted coordinates rather than comparing raw WGS84 GPS', async () => {
  let requested = 0
  const value = await checkStationProximity(station, dependencies({ geolocation: {
    getCurrentPosition(resolve, reject, options) {
      requested++
      assert.deepEqual(options, { enableHighAccuracy: true, timeout: 8000, maximumAge: 0 })
      resolve(position)
    },
  } }))
  assert.equal(value.kind, 'near'); assert.equal(value.distance, 0); assert.equal(requested, 1)
})

test('missing station coordinate avoids any permission/map request; invalid locations never fabricate distance', async () => {
  for (const target of [null, {}, { longitude: '', latitude: 31 }, { longitude: 0, latitude: 0 }]) {
    const result = await checkStationProximity(target, { loadMap: () => assert.fail('no map') })
    assert.equal(result.kind, 'unavailable')
  }
  await assert.rejects(checkStationProximity(station, dependencies({ geolocation: {
    getCurrentPosition: resolve => resolve({ coords: { longitude: NaN, latitude: 0 } }),
  } })), /设备返回的位置无效/)
  assert.throws(() => proximityResult(station, position, []), /坐标转换失败/)
})

test('denial, unsupported/insecure browsers and conversion failures never produce an outside verdict', async () => {
  await assert.rejects(checkStationProximity(station, dependencies({ secure: false })), /HTTPS/)
  await assert.rejects(checkStationProximity(station, dependencies({ geolocation: null })), /不支持定位/)
  for (const code of [1, 2, 3]) {
    await assert.rejects(checkStationProximity(station, dependencies({ geolocation: { getCurrentPosition: (yes, no) => no({ code }) } })), error => error.code === code)
  }
  await assert.rejects(checkStationProximity(station, dependencies({ loadMap: async () => ({ convertFrom: (_p, _t, cb) => cb('error', {}) }) })), /转换暂不可用/)
  await assert.rejects(checkStationProximity(station, dependencies({ loadMap: async () => { throw new Error('SDK网络失败') } })), /SDK网络失败/)
})

function reminder(check) {
  const source = readFileSync(new URL('../src/components/StationLocationReminder.vue', import.meta.url), 'utf8')
  const code = parse(source).descriptor.scriptSetup.content.replace(/^import .*$/gm, '')
  let opens = 0, unmount
  const context = {
    window: { matchMedia: () => ({ matches:true }), HTMLDialogElement: class { showModal() {} } },
    navigator: {}, AbortController, setTimeout, clearTimeout, checkStationProximity:check,
    loadAmapSdk() {}, defineExpose() {}, ref: value => ({value}), nextTick: async () => {},
    onBeforeUnmount(fn) { unmount = fn },
  }
  const api = runInNewContext(code + '\n;({ confirm, dialog, locate, finish, retryFailed })', context)
  api.dialog.value = { showModal: () => opens++ }
  return { ...api, opens: () => opens, unmount }
}

test('the mobile component never opens even a transient dialog for near, uncertain or failed checks', async () => {
  for (const kind of ['near','uncertain','unavailable','error']) {
    const ui = reminder(async () => { if (kind === 'error') throw { code:1 }; return { kind } })
    assert.equal(await ui.confirm(station), true)
    assert.equal(ui.opens(), 0)
  }
})

test('only verified distance opens a dialog; failed retry does not submit, near retry continues', async () => {
  let kind = 'outside'
  const ui = reminder(async () => ({ kind }))
  const pending = ui.confirm(station)
  assert.equal(ui.opens(), 0)
  await new Promise(resolve => setImmediate(resolve))
  assert.equal(ui.opens(), 1)
  kind = 'unavailable'
  await ui.locate()
  assert.equal(ui.retryFailed.value, true)
  kind = 'near'
  await ui.locate()
  assert.equal(await pending, true)
  assert.equal(ui.opens(), 1)
})

test('skipping or leaving while waiting invalidates late distance warnings', async () => {
  for (const skip of [true, false]) {
    let complete
    const ui = reminder(() => new Promise(resolve => { complete = resolve }))
    const pending = ui.confirm(station)
    if (skip) ui.finish(true)
    else ui.unmount()
    complete({ kind:'outside' })
    assert.equal(await pending, skip)
    await new Promise(resolve => setImmediate(resolve))
    assert.equal(ui.opens(), 0)
  }
})

test('cancelled requests and late GPS callbacks cannot load a map or continue checks', async () => {
  const controller = new AbortController()
  let gps
  const request = checkStationProximity(station, dependencies({ signal: controller.signal,
    geolocation: { getCurrentPosition: resolve => { gps = resolve } }, loadMap: () => assert.fail('late map load'),
  }))
  controller.abort()
  await assert.rejects(request, /取消/)
  gps(position)
  await new Promise(resolve => setImmediate(resolve))
})

test('a stalled SDK or GPS does not leave the workflow waiting beyond ten seconds', async t => {
  t.mock.timers.enable({ apis: ['setTimeout'] })
  const request = checkStationProximity(station, dependencies({ geolocation: { getCurrentPosition() {} } }))
  t.mock.timers.tick(10000)
  await assert.rejects(request, error => error.code === 3)
})

test('shared modal and both submit pages compile; desktop bypass, opt-out and unmount cancellation stay available', () => {
  for (const file of ['components/StationLocationReminder.vue', 'views/inspection/RegisterView.vue', 'views/inspection/MyIssuesView.vue']) {
    const source = readFileSync(new URL('../src/' + file, import.meta.url), 'utf8')
    const { descriptor, errors } = parse(source)
    assert.deepEqual(errors, [])
    const script = compileScript(descriptor, { id: 'location-test' })
    assert.deepEqual(compileTemplate({ source: descriptor.template.content, filename: file, id: 'location-test', compilerOptions: { bindingMetadata: script.bindings } }).errors, [])
    for (const style of descriptor.styles) assert.deepEqual(compileStyle({ source: style.content, id: 'location-test', scoped: style.scoped }).errors, [])
    if (file.startsWith('views')) {
      assert.equal((source.match(/<StationLocationReminder /g) || []).length, 1)
      assert.match(source, /if \(!await stationLocationRef.value.confirm\(/)
      assert.doesNotMatch(source, /formData.append\(['"](?:latitude|longitude|location|accuracy)/)
    } else {
      assert.match(source, /if \(!window.matchMedia\('\(max-width: 768px\)'\).matches\) return true/)
      assert.match(source, /返回核对/); assert.match(source, /仍然提交/); assert.match(source, /跳过核对并提交/)
      assert.match(source, /@cancel.prevent="finish\(false\)"/)
      assert.match(source, /onBeforeUnmount\(\(\) => \{ disposed = true; finish\(false\) \}\)/)
      assert.match(source, /request !== sequence/)
    }
  }
})
