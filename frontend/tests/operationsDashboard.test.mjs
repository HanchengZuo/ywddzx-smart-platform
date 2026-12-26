import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { parse, compileTemplate, compileScript } from '@vue/compiler-sfc'
import { operationsPages, operationsMenuPages, getVisibleOperationsPages } from '../src/config/operationsCatalog.js'
import { PAGE_VISIBILITY_GROUPS } from '../src/config/pageVisibilityCatalog.js'
import { auditProgress, intakeMetrics, intakeSignals, monthlyTrend } from '../src/utils/operationsIntake.js'
import { cockpitScopeRows, operationsScopeLabel } from '../src/utils/operationsScope.js'

test('station history distinguishes pending stages and fills empty months', () => {
  const summary = { total: 6, reviewed: 6, pending_confirmation: 1, pending_audit: 3, active_days: 2 }
  const metrics = intakeMetrics({ station_view: true, summary, records: { onsite_visits: 2 },
    highlight_summary: { count: 0, approved: 0, rejected: 0 } })
  assert.deepEqual(metrics.map(m => m.label), ['现场巡检触达站次','已登记问题','待确认','待审核登记','活跃登记日','亮点登记'])
  assert.deepEqual(metrics.map(m => m.value), [2, 10, 1, 3, 2, 0])
  assert.equal(auditProgress(summary), 60)
  assert.deepEqual(monthlyTrend([{ day: '2025-12-01', registered: 2 }, { day: '2025-12-31', registered: 4 }], '2026-02-01'),
    [{ day: '2025-12', registered: 6 }, { day: '2026-01', registered: 0 }, { day: '2026-02', registered: 0 }])
})

test('cockpit scope preview respects the hard station boundary and separates issue and record scopes', () => {
  const account = { role: 'station_manager', station_name: '甲站',
    permissions: { view_all_inspection_issues: true, limit_record_station_region_scope: true,
      limit_issue_inspection_table_scope: true },
    inspection_table_scope_ids: { limit_issue_inspection_table_scope: [3] },
    station_region_scope_values: { limit_record_station_region_scope: ['松金'] } }
  assert.equal(cockpitScopeRows(account, [])[0].value, '甲站')
  assert.match(cockpitScopeRows(account, [], true)[0].value, /本站/)
  const rows = cockpitScopeRows({ ...account, role: 'finance' }, [{ id: 3, table_name: '财务表' }])
  assert.equal(rows[0].scope, '财务表')
  assert.equal(rows[1].value, '松金')
  assert.equal(rows[1].scope, '全部检查表')
  assert.equal(cockpitScopeRows({ role: 'area_safety', permissions: {
    limit_issue_station_region_scope: true, limit_issue_inspection_table_scope: true } }, [], true)[0].scope, '全部检查表')
})

test('one scope label distinguishes all regions, entire region and individual station', () => {
  const options = [{ region: '浦东', stations: [{ id: 12, name: '甲站' }] }]
  assert.equal(operationsScopeLabel({ region: '', station_id: '' }, options), '全部可见片区')
  assert.equal(operationsScopeLabel({ region: '浦东', station_id: '' }, options), '浦东')
  assert.equal(operationsScopeLabel({ region: '浦东', station_id: '12' }, options), '浦东 / 甲站')
  assert.equal(
    operationsScopeLabel({ region: '浦东', station_id: '13' }, options),
    '浦东 / 站点 #13',
  )
})

test('cascading scope edits drafts only; polling and drilldowns retain the applied station', () => {
  const source = readFileSync(
    new URL('../src/views/operations/OperationsDashboardView.vue', import.meta.url),
    'utf8',
  )
  assert.match(source, /<OperationsScopePicker v-model="draftScope"/)
  assert.ok(!source.includes('<select v-model="draft.region">'))
  assert.match(source, /station_id: ''/)
  assert.match(source, /set: \(scope\) => Object.assign\(draft.value, scope\)/)
  assert.match(source, /background \? applied.value : draft.value/)
  assert.match(source, /params: \{ \.\.\.applied.value, \.\.\.detailFilters, page: pageNumber \}/)
  assert.match(source, /scopeOptions.value = response.data.scope_options/)
  const picker = readFileSync(
    new URL('../src/views/operations/OperationsScopePicker.vue', import.meta.url),
    'utf8',
  )
  assert.ok(!picker.includes('axios'))
  assert.match(picker, /station_id: station \? String\(station\) : ''/)
  assert.match(picker, /@keydown.esc.stop.prevent/)
  assert.match(picker, /removeEventListener\('pointerdown', outside\)/)
})

test('visual signals use active days and current intake modes, never reviewed-only counts', () => {
  const data = {
    summary: { total: 277, active_days: 3, reviewed: 0 },
    trend: [
      { day: '2026-10-10', registered: 119 },
      { day: '2026-10-09', registered: 96 },
      { day: '2026-10-08', registered: 62 },
    ],
    modes: [
      { mode: '现场', count: 97, stations: 36 },
      { mode: '视频', count: 180, stations: 46 },
    ],
  }
  const before = JSON.stringify(data)
  const signals = intakeSignals(data)
  assert.equal(signals.peak.day, '2026-10-10')
  assert.equal(signals.activeDayAverage, '92.3')
  assert.equal(signals.modeTotal, 277)
  assert.equal(signals.modes[0].share, (97 / 277) * 100)
  assert.equal(signals.modes[1].offset, signals.modes[0].share)
  assert.ok(Math.abs(signals.modes.reduce((sum, row) => sum + row.share, 0) - 100) < 1e-10)
  assert.equal(JSON.stringify(data), before)
})
test('empty and single-mode visual signals avoid NaN or fabricated peaks', () => {
  assert.deepEqual(intakeSignals(null), {
    peak: null,
    activeDayAverage: '—',
    modeTotal: 0,
    modes: [],
  })
  const data = {
    summary: { total: 0, active_days: 0 },
    trend: [{ day: '2026-10-01', registered: 0 }],
    modes: [{ mode: '现场', count: 0 }],
  }
  assert.equal(intakeSignals(data).peak, null)
  assert.equal(intakeSignals(data).modes[0].share, 0)
  data.modes[0].count = 2
  assert.equal(intakeSignals(data).modes[0].share, 100)
})
test('equal daily peaks are selected deterministically by earliest date', () => {
  const signals = intakeSignals({
    trend: [
      { day: '2026-10-10', registered: 5 },
      { day: '2026-10-08', registered: 5 },
    ],
  })
  assert.equal(signals.peak.day, '2026-10-08')
})

test('collecting month shows registration metrics even before the first audit', () => {
  const data = {
    summary: {
      total: 180,
      live: 180,
      pending_audit: 180,
      reviewed: 0,
      valid: 0,
      closed: 0,
      destroyed: 0,
      discovery_stations: 32,
      active_days: 8,
    },
    records: { stations: 42, records: 68 },
    highlight_summary: { count: 6, pending: 6, approved: 0, rejected: 0 },
  }
  const metrics = intakeMetrics(data)
  assert.deepEqual(
    metrics.map((r) => r.value),
    [42, 180, 180, 32, 8, 6],
  )
  assert.equal(auditProgress(data.summary), 0)
  assert.ok(metrics.every((r) => !r.label.includes('闭环') && !r.label.includes('有效问题')))
})
test('empty scope and missing record rights never fabricate coverage or percentages', () => {
  const data = {
    summary: {
      total: 0,
      live: 0,
      pending_audit: 0,
      reviewed: 0,
      destroyed: 0,
      discovery_stations: 0,
      active_days: 0,
    },
    records: null,
    highlight_summary: { count: 0, pending: 0, approved: 0, rejected: 0 },
  }
  assert.equal(intakeMetrics(data)[0].value, '—')
  assert.equal(auditProgress(data.summary), 0)
  assert.equal(auditProgress({ total: 10, reviewed: 7 }), 70)
  assert.deepEqual(intakeMetrics(null), [])
})
test('primary panels drill down into pending-inclusive data, workflow remains secondary', () => {
  const source = readFileSync(
    new URL('../src/views/operations/OperationsDashboardView.vue', import.meta.url),
    'utf8',
  )
  assert.match(source, /trendY\(point.registered\)/)
  assert.match(source, /live: '1'/)
  assert.match(source, /<details class="downstream" :open="stationView">/)
  assert.match(source, /当前在库问题/)
  assert.ok(!source.includes("showDetails(region + ' · 有效问题'"))
  assert.ok(!source.includes('closurePercent'))
})
test('large-screen instruments scale with their panels and release chart observers', () => {
  const source = readFileSync(
    new URL('../src/views/operations/OperationsDashboardView.vue', import.meta.url),
    'utf8',
  )
  assert.match(source, /new ResizeObserver/)
  assert.match(source, /onBeforeUnmount\(\(\) => \{\s+chartObserver\?\.disconnect\(\)/)
  assert.match(source, /--c-unit: clamp/)
  assert.match(source, /align-content: start/)
  assert.match(source, /单日登记峰值/)
  assert.match(source, /活跃日均登记/)
  assert.ok(!source.includes('max-height: 165px'))
  assert.ok(!source.includes('1fr) 172px auto'))
})

for (const component of ['OperationsDashboardView', 'RegionTable', 'OperationsScopePicker']) {
  test(`${component} compiles`, () => {
    const filename = new URL(`../src/views/operations/${component}.vue`, import.meta.url)
    const { descriptor, errors } = parse(readFileSync(filename, 'utf8'))
    assert.deepEqual(errors, [])
    assert.deepEqual(
      compileTemplate({
        source: descriptor.template.content,
        filename: filename.pathname,
        id: component,
      }).errors,
      [],
    )
    assert.doesNotThrow(() => compileScript(descriptor, { id: component }))
  })
}
test('cockpit and expert keep separate permissions with guarded redirects from retired menus', () => {
  assert.equal(operationsPages.length, 3)
  assert.notEqual(operationsPages[1].permission, operationsPages[0].permission)
  assert.equal(operationsPages[1].path, '/operations/panorama')
  assert.equal(operationsPages[2].path, '/operations/expert')
  assert.equal(operationsPages[0].permission, 'view_operations_overview')
  assert.equal(operationsPages[0].title, '运营驾驶舱')
  assert.ok(
    operationsPages.every(
      (page) => page.path.startsWith('/operations/') && page.permission !== 'view_station_map',
    ),
  )
  const router = readFileSync(new URL('../src/router/index.js', import.meta.url), 'utf8')
  assert.ok(router.includes('hasPermission(role, permissions, operationsPage.permission)'))
  assert.ok(
    router.includes("{ path: '/operations/rectification', redirect: '/operations/overview' }"),
  )
  assert.ok(router.includes("{ path: '/operations/insights', redirect: '/operations/overview' }"))
  const catalog = readFileSync(
    new URL('../src/config/pageVisibilityCatalog.js', import.meta.url),
    'utf8',
  )
  assert.ok(catalog.includes('operationsMenuPages.map'))
})

test('smart operations includes reports after expert without a separate AI group', () => {
  assert.equal(PAGE_VISIBILITY_GROUPS[0].title, '智能运营系统')
  assert.ok(!PAGE_VISIBILITY_GROUPS.some(group => group.key === 'ai'))
  assert.deepEqual(
    operationsMenuPages.map((page) => page.title),
    ['运营驾驶舱', '全景画像', '站点地图', '专家问答', 'AI报告生成'],
  )
  assert.equal(operationsMenuPages[1].permission, 'view_panorama')
  assert.equal(operationsMenuPages[2].permission, 'view_station_map')
  assert.equal(operationsMenuPages[3].permission, 'view_expert_qa')
  assert.deepEqual(
    PAGE_VISIBILITY_GROUPS[0].pages.map((page) => page.path),
    operationsMenuPages.map((page) => page.path),
  )
  const source = readFileSync(new URL('../src/App.vue', import.meta.url), 'utf8')
  assert.match(source, /v-for="page in visibleOperationsPages"/)
})

test('report-only users retain their independent access and global visibility applies even to root', () => {
  const paths = (role, permissions, hidden = []) =>
    getVisibleOperationsPages(role, permissions, path => !hidden.includes(path)).map(page => page.path)
  const reports = ['/inspection/reports']
  const department = { view_department_inspection_reports: true }
  assert.deepEqual(paths('supervisor', { view_inspection_reports: true }), reports)
  assert.deepEqual(paths('finance', department), reports)
  assert.deepEqual(paths('station_manager', department), [])
  assert.deepEqual(paths('finance', department, reports), [])
  assert.deepEqual(paths('supervisor', { view_expert_qa: true }), ['/operations/expert'])
  assert.deepEqual(paths('root', {}, reports), ['/operations/overview', '/operations/panorama', '/inspection/station-map', '/operations/expert'])
})
