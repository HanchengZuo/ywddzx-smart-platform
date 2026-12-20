import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parse, compileScript, compileTemplate } from '@vue/compiler-sfc'
import { coverageQuery, currentCoveragePeriod, stationCoordinates, filterUncoveredStations, stationGapNote } from '../src/utils/schedulingCoverage.js'
import { schedulingMenuPages } from '../src/config/schedulingCatalog.js'
import { amapStationLabel } from '../src/utils/amapSdk.js'

test('gap search respects station region and explains alternatives and exemptions', () => {
  const a = { region:'浦东', station_name:'甲', gaps:[{ key:'retail', name:'非油检查表（现场）' }] }
  const b = { ...a, region:'宝静' }
  assert.deepEqual(filterUncoveredStations([a,b], '浦东', '非油'), [a])
  assert.deepEqual(filterUncoveredStations([a,b], '', '计量'), [])
  assert.equal(stationGapNote(a), '')
  assert.match(stationGapNote({ lock_reason:'linked', gaps:[{key:'metering_video'}] }), /联动锁站.*任选一项/)
  assert.match(stationGapNote({ lock_reason:'exception' }), /免检/)
})

test('both maps share literal station labels directly above pins with white halo', () => {
  assert.deepEqual(amapStationLabel('甲站'), {
    content:'甲站',direction:'top',offset:[0,-4],style:{ fontSize:12,fontWeight:'600',fillColor:'#0f172a',strokeColor:'#ffffff',strokeWidth:3,padding:[2,4] },
  })
  assert.equal(amapStationLabel('<script>test</script>').content, '<script>test</script>')
  for (const path of ['components/SchedulingMapCanvas.vue','views/inspection/StationMapView.vue']) {
    assert.match(readFileSync(new URL('../src/' + path, import.meta.url), 'utf8'), /text: amapStationLabel\(station.station_name\)/)
  }
})

test('scheduling map keeps station names and region filtering without region overlays or controls', () => {
  const canvas = readFileSync(new URL('../src/components/SchedulingMapCanvas.vue', import.meta.url), 'utf8')
  const page = readFileSync(new URL('../src/views/inspection/SchedulingMapView.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(canvas, /sdk\.Polygon|regionPoints|片区区划|showRegions/)
  assert.match(canvas, /const positions = located.value.map\(stationCoordinates\)/)
  assert.match(page, /<select\b[^>]*\bv-model="region"[^>]*>/)
  assert.doesNotMatch(page, /region_points|region-points|蓝色片区/)
})

test('period controls automatically query without action buttons, retain old results and clean up polling', () => {
  const page = readFileSync(new URL('../src/views/inspection/SchedulingMapView.vue', import.meta.url), 'utf8')
  const canvas = readFileSync(new URL('../src/components/SchedulingMapCanvas.vue', import.meta.url), 'utf8')
  assert.doesNotMatch(page, /查看未检查站点|更新当前周期覆盖|reloadApplied|@submit|refresh-indicator/)
  assert.match(page, /watch\(requestedKey,.*loader.select/)
  assert.match(page, /当前保留/)
  assert.match(page, /loader.dispose\(\)/)
  assert.match(page, /polling.dispose\(\)/)
  assert.match(page, /removeEventListener\('visibilitychange', syncAutoRefresh\)/)
  assert.match(canvas, /if \(fittedKey !== props.viewportKey\)/)
})

test('Beijing date defaults correctly across UTC year and quarter boundaries', () => {
  assert.deepEqual(currentCoveragePeriod(new Date('2026-12-31T16:01:00Z')), { mode:'offline',year:2027,quarter:1,month:1 })
  assert.equal(currentCoveragePeriod(new Date('2026-09-30T16:00:00Z')).quarter, 4)
})
test('query sends only the selected mode’s date fields', () => {
  const draft = { mode:'offline',year:2026,quarter:4,month:10 }
  assert.deepEqual(coverageQuery(draft), { mode:'offline',year:2026,quarter:4 })
  assert.deepEqual(coverageQuery({ ...draft,mode:'annual' }), { mode:'annual',year:2026 })
  assert.throws(() => coverageQuery({ mode:'annual',year:2101 }))
  assert.deepEqual(coverageQuery({ ...draft,mode:'online' }), { mode:'online',year:2026,month:10 })
  for (const value of [{ ...draft,quarter:0 },{ ...draft,quarter:1.1 },{ ...draft,year:1999 },{ ...draft,year:2101 },{ ...draft,mode:'bad' },{ ...draft,mode:'online',month:13 }]) assert.throws(() => coverageQuery(value))
})
test('missing or invalid coordinates stay in the list but cannot make false pins', () => {
  for (const [longitude,latitude] of [[null,null],['',''],[undefined,31],[0,0],[181,31],[121,91],['bad',31]]) assert.equal(stationCoordinates({ longitude,latitude }), null)
  assert.deepEqual(stationCoordinates({ longitude:'121.5',latitude:'31.2' }), [121.5,31.2])
})
test('local region and keyword filters do not mutate the server coverage result', () => {
  const rows = [{ station_id:1,station_name:'甲站',region:'浦东',address:'甲路' },{ station_id:2,station_name:'乙站',region:'嘉青',address:'上海 Road' }]
  assert.deepEqual(filterUncoveredStations(rows, '浦东', '甲路'), [rows[0]])
  assert.deepEqual(filterUncoveredStations(rows, '', 'ROAD'), [rows[1]])
  assert.equal(filterUncoveredStations(rows, '', '').length, 2)
  assert.deepEqual(filterUncoveredStations(rows, '嘉青', '甲站'), [])
  assert.equal(rows.length, 2)
})
test('scheduling map retains its independent permission and URL in the scheduling group', () => {
  assert.equal(schedulingMenuPages[0].permission, 'view_scheduling_map')
  assert.equal(schedulingMenuPages[0].path, '/inspection/scheduling-map')
})
for (const path of ['components/SchedulingMapCanvas.vue','views/inspection/SchedulingMapView.vue','views/inspection/StationMapView.vue']) {
  test(`actual map component compiles: ${path}`, () => {
    const source = readFileSync(new URL('../src/' + path, import.meta.url), 'utf8')
    const { descriptor,errors } = parse(source)
    assert.deepEqual(errors, [])
    const script = compileScript(descriptor, { id:'coverage-test' })
    const output = compileTemplate({ source:descriptor.template.content,filename:path,id:'coverage-test',compilerOptions:{ bindingMetadata:script.bindings } })
    assert.deepEqual(output.errors, [])
  })
}
test('SDK loader is shared, deduplicated, and can retry a failed network load', async () => {
  const appended = []
  globalThis.window = { setTimeout, clearTimeout }
  globalThis.document = { createElement:() => ({ remove() { this.removed = true } }),head:{ appendChild:script => appended.push(script) } }
  try {
    const { loadAmapSdk,amapPinIcon } = await import('../src/utils/amapSdk.js?coverage-test')
    const first = loadAmapSdk()
    assert.equal(first, loadAmapSdk())
    assert.equal(appended.length, 1)
    appended[0].onerror()
    await assert.rejects(first, /高德地图/)
    assert.equal(appended[0].removed, true)
    const retry = loadAmapSdk()
    assert.equal(appended.length, 2)
    window.AMap = { Map:class {} }
    appended[1].onload()
    assert.equal(await retry, window.AMap)
    assert.equal(await loadAmapSdk(), window.AMap)
    assert.equal(appended.length, 2)
    assert.equal(amapPinIcon('#abc'), amapPinIcon('#abc'))
    assert.notEqual(amapPinIcon('#abc'), amapPinIcon('#def'))
  } finally { delete globalThis.window; delete globalThis.document }
})
