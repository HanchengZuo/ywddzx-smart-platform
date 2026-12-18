import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import {
  filterScheduleRows,
  hasUnassignedWorkOnly,
  inspectorPreview,
  scheduleCellEditable,
  scheduleCounts,
  stationScheduleProgress,
  scheduleRowLocked,
  scheduleCellMatches,
  scheduleCellColor,
  scheduleCellAwaitingConfirmation,
} from '../src/utils/inspectionSchedule.js'
import { unpackScheduleBoard } from '../src/utils/scheduleBoardWire.js'

const people = [1, 2, 3].map((id) => ({ id, display_name: '人员' + id }))

test('row execution locks preserve plan status but disable all assigned/unassigned editors', () => {
  assert.equal(scheduleCellEditable({status:'assigned',row_locked:true},true),false)
  assert.equal(scheduleCellEditable({status:'unassigned',row_locked:true},true),false)
  assert.equal(scheduleRowLocked({cells:{a:{status:'completed'},b:{status:'assigned'}}}),true)
  assert.equal(scheduleRowLocked({locked:true,cells:{a:{status:'assigned'}}}),true)
  assert.equal(scheduleRowLocked({locked:false,cells:{a:{status:'completed'},b:{status:'unassigned'}}}),false)
  assert.equal(scheduleCellEditable({status:'unassigned',unconfirmed_count:1,row_locked:false},true),false)
  assert.equal(scheduleRowLocked({cells:{a:{status:'assigned',overdue:true}}}),false)
})
const completed = { status: 'completed', assignees: [people[0]], completed_inspectors: people }
const assigned = { status: 'assigned', assignees: [people[1]], completed_inspectors: [] }
const rows = [
  { region: '松金', station_name: '甲站', cells: { a: completed, b: assigned } },
  {
    region: '浦东',
    station_name: '乙站',
    cells: { a: { status: 'unassigned' }, b: { status: 'unavailable' } },
  },
]

test('unlocked filter follows station locks, not completion or assignment status', () => {
  const free = { status: 'unassigned' }
  const exempt = { locked: false, region: '浦东', station_name: '甲站', cells: { a: completed, b: free } }
  const planned = { locked: false, region: '松金', station_name: '乙站', cells: { a: assigned, b: free } }
  const annual = { locked: false, cells: { site: free, video: { status: 'unavailable', applicable: false } } }
  const stations = [exempt, planned, annual,
    { locked: true, cells: { a: free } }, // linked field board
    { locked: true, cells: { a: { ...free, unconfirmed_count: 1 } } },
    { cells: { a: { status: 'exception' } } },
  ]
  const unlocked = filterScheduleRows(stations, '', '', 'unlocked')
  assert.deepEqual(unlocked, [exempt, planned, annual])
  assert.deepEqual(unlocked.filter(hasUnassignedWorkOnly), [exempt, annual])
  assert.deepEqual(filterScheduleRows(stations, '松金', '乙', 'unlocked', 'red', '人员2'), [planned])
  assert.deepEqual(filterScheduleRows(stations, '', ''), stations)
  assert.equal(hasUnassignedWorkOnly({ cells: { a: completed, b: { ...free, unconfirmed_count: 1 } } }), false)
  assert.equal(hasUnassignedWorkOnly({ cells: { a: { ...assigned, overdue: true } } }), false)
})

test('blue waiting confirmation takes priority over overdue yellow without crediting completion', () => {
  const cell={status:'assigned',overdue:true,unconfirmed_count:1,pending_confirmation_count:1,row_locked:true,
    assignees:[{display_name:'计划人',username:'planned'}],pending_inspectors:[{display_name:'实际录入人',username:'actual'}]}
  assert.equal(scheduleCellColor(cell),'blue')
  assert.equal(scheduleCellColor({...cell,overdue:false}),'blue')
  assert.equal(scheduleCellColor({...cell,status:'unassigned',assignees:[]}),'blue')
  assert.equal(scheduleCellColor({...cell,pending_confirmation_count:0}),'yellow')
  assert.equal(scheduleCellColor({...cell,pending_confirmation_count:undefined}),'yellow')
  assert.equal(scheduleCellColor({...cell,status:'completed'}),'green')
  assert.equal(scheduleCellColor({...cell,status:'exception'}),'gray')
  assert.equal(scheduleCellColor({...cell,status:'unavailable'}),'gray')
  assert.equal(scheduleCellAwaitingConfirmation(undefined),false)
  const row={station_name:'甲站',region:'松金',cells:{safety:cell}}
  assert.deepEqual(filterScheduleRows([row],'','','','blue','ACTUAL'),[row])
  assert.deepEqual(filterScheduleRows([row],'','','','yellow','actual'),[])
  assert.equal(scheduleCounts([row]).completed,0)
  assert.equal(scheduleCounts([row]).assigned,1)
  assert.equal(scheduleCellEditable(cell,true),false)
})

test('color filters use actual cell fill, distinguish overdue plans, and intersect people in the same cell', () => {
  const cells = [
    {status:'completed',assignees:[{display_name:'原安排',username:'planned'}],completed_inspectors:[{display_name:'实绩人',username:'actual'}]},
    {status:'assigned',overdue:false,assignees:[{display_name:'张三',username:'zhangsan'}]},
    {status:'assigned',overdue:true,assignees:[{display_name:'李四',username:'lisi'}]},
    {status:'unassigned'}, {status:'unavailable',applicable:false}, {status:'exception'},
  ]
  assert.deepEqual(cells.map(scheduleCellColor), ['green','red','yellow','neutral','gray','gray'])
  assert.equal(scheduleCellMatches(cells[0], 'green', ' ACTUAL '), true)
  assert.equal(scheduleCellMatches(cells[0], 'green', 'planned'), true)
  assert.equal(scheduleCellMatches(cells[1], 'yellow', '张三'), false)
  assert.equal(scheduleCellMatches(cells[1], 'red', 'zhang'), true)
  const stations = [
    {station_name:'甲',region:'浦东',cells:{a:cells[0],b:cells[1]}},
    {station_name:'乙',region:'松金',cells:{a:cells[2],b:cells[3]}},
  ]
  assert.deepEqual(filterScheduleRows(stations, '', '', '', 'green', 'zhang'), [])
  assert.deepEqual(filterScheduleRows(stations, '松金', '乙', 'assigned', 'yellow', 'lisi'), [])
  assert.deepEqual(filterScheduleRows(stations, '', '', '', 'yellow', 'lisi'), [stations[1]])
  assert.deepEqual(filterScheduleRows(stations, '', '', '', 'red'), [stations[0]])
  assert.equal(stations[0].cells.a.status,'completed')
})

test('completed cells display actual people, not the planned person; long lists have a count', () => {
  assert.equal(inspectorPreview(completed), '人员1、人员2 等3人')
  assert.equal(inspectorPreview(assigned), '人员2')
  assert.equal(inspectorPreview({ status: 'unassigned' }), '')
  assert.equal(scheduleCellEditable(completed, true), false)
  assert.equal(scheduleCellEditable(assigned, true), true)
  assert.equal(scheduleCellEditable(assigned, false), false)
  assert.equal(scheduleCellEditable({ status: 'unavailable' }, true), false)
})
test('local filters intersect and preserve business roster order; summary excludes unavailable', () => {
  assert.deepEqual(filterScheduleRows(rows, '', ''), rows)
  assert.deepEqual(filterScheduleRows(rows, '松金', '甲', 'assigned'), [rows[0]])
  assert.deepEqual(filterScheduleRows(rows, '浦东', '', 'completed'), [])
  assert.deepEqual(scheduleCounts(rows), { completed: 0, assigned: 1, unassigned: 1, total: 2,
    partialCompleted: 1, partialAssigned: 0, blocked: 1 })
})

test('station counts are mutually exclusive; partial inspection does not mean station completion', () => {
  const row = statuses => ({ cells: Object.fromEntries(statuses.map((status, i) => [i, { status }])) })
  const cases = [
    [Array(6).fill('completed'), 'completed', false, false],
    [Array(3).fill('assigned'), 'assigned', false, false],
    [['completed', ...Array(5).fill('assigned')], 'assigned', true, false],
    [['completed', ...Array(5).fill('unassigned')], 'unassigned', true, false],
    [['assigned', 'unassigned', 'unassigned'], 'unassigned', false, true],
    [['completed', 'assigned', 'unassigned'], 'unassigned', true, true],
  ]
  const stations = cases.map(([statuses]) => row(statuses))
  cases.forEach(([, status, partialCompleted, partialAssigned], i) => {
    const progress = stationScheduleProgress(stations[i])
    assert.equal(progress.status, status)
    assert.equal(progress.partialCompleted, partialCompleted)
    assert.equal(progress.partialAssigned, partialAssigned)
  })
  const counts = scheduleCounts(stations)
  assert.deepEqual(counts, { completed: 1, assigned: 2, unassigned: 3, total: 6,
    partialCompleted: 3, partialAssigned: 2, blocked: 0 })
  assert.equal(counts.completed + counts.assigned + counts.unassigned, counts.total)
})

test('annual video exemptions are distinct from missing/disabled required checklists', () => {
  const site = { status: 'completed', applicable: true }
  const exempt = { cells: { site, video: { status: 'unavailable', applicable: false } } }
  assert.equal(stationScheduleProgress(exempt).status, 'completed')
  assert.equal(stationScheduleProgress(exempt).total, 1)
  const monitoredDown = { cells: { site, video: { status: 'unassigned', applicable: true } } }
  assert.equal(stationScheduleProgress(monitoredDown).status, 'unassigned')
  assert.equal(stationScheduleProgress(monitoredDown).partialCompleted, true)
  const missing = { cells: { site, other: { status: 'unavailable', applicable: true } } }
  assert.equal(stationScheduleProgress(missing).status, 'unassigned')
  assert.equal(stationScheduleProgress(missing).blocked, true)
  assert.equal(stationScheduleProgress({ cells: {} }).status, 'unassigned')
  assert.equal(stationScheduleProgress({ cells: {} }).blocked, true)
})

test('station state filters agree with counters and auxiliary partial-state filters preserve row order', () => {
  const stations = [
    { station_name: '甲', region: '松金', cells: { a: { status: 'completed' }, b: { status: 'assigned' } } },
    { station_name: '乙', region: '浦东', cells: { a: { status: 'completed' }, b: { status: 'completed' } } },
    { station_name: '丙', region: '松金', cells: { a: { status: 'completed' }, b: { status: 'unassigned' } } },
    { station_name: '丁', region: '松金', cells: { a: { status: 'assigned' }, b: { status: 'unassigned' } } },
    { station_name: '戊', region: '松金', cells: { a: { status: 'unavailable', applicable: true } } },
  ]
  const counts = scheduleCounts(stations)
  for (const state of ['completed', 'assigned', 'unassigned']) {
    const filtered = filterScheduleRows(stations, '', '', state)
    assert.equal(filtered.length, counts[state])
    assert.equal(scheduleCounts(filtered)[state], filtered.length)
  }
  assert.deepEqual(filterScheduleRows(stations, '', '', 'partial_completed').map(r => r.station_name), ['甲', '丙'])
  assert.deepEqual(filterScheduleRows(stations, '', '', 'partial_assigned').map(r => r.station_name), ['丁'])
  assert.deepEqual(filterScheduleRows(stations, '松金', '戊', 'blocked').map(r => r.station_name), ['戊'])
})

test('every combination of six checklist states counts each station once, never each cell', () => {
  const states = ['completed', 'assigned', 'unassigned', 'unavailable']
  for (let code = 0; code < 4 ** 6; code++) {
    let n = code
    const cells = {}
    for (let i = 0; i < 6; i++) { cells[i] = { status: states[n % 4], applicable: true }; n = Math.floor(n / 4) }
    const station = { cells }
    const progress = stationScheduleProgress(station)
    const counts = scheduleCounts([station])
    assert.equal(counts.completed + counts.assigned + counts.unassigned, 1)
    assert.equal(counts[progress.status], 1)
    if (progress.status === 'completed') assert.ok(Object.values(cells).every(c => c.status === 'completed'))
    if (progress.status === 'assigned') assert.ok(Object.values(cells).every(c => ['completed', 'assigned'].includes(c.status)))
  }
})
test('new independent rights replace retired plan routes and no longer render plan todos', () => {
  const router = readFileSync(new URL('../src/router/index.js', import.meta.url), 'utf8')
  const app = readFileSync(new URL('../src/App.vue', import.meta.url), 'utf8')
  assert.match(router, /InspectionScheduleView/)
  assert.match(router, /view_inspection_schedule/)
  assert.doesNotMatch(app, /planAssignmentPending|plan-todo|view_inspection_plans/)
  const panel = readFileSync(
    new URL('../src/components/InspectionSchedulePanel.vue', import.meta.url),
    'utf8',
  )
  assert.match(panel, /revision: selection.value.revision/)
  assert.match(panel, /controller\?\.abort\(\)/)
  assert.match(panel, /polling.dispose\(\)/)
})

const panelSource = readFileSync(
  new URL('../src/components/InspectionSchedulePanel.vue', import.meta.url),
  'utf8',
)
test('schedule station counts retain their rules without redundant scope or partial-completion banners', () => {
  const template = panelSource.slice(0, panelSource.indexOf('<script setup>'))
  assert.doesNotMatch(template, /按单元格计数|有已检查项|有已排班项|有待排班项/)
  assert.doesNotMatch(template, /当前筛选共|每站只计一次|其中部分已检查/)
  assert.match(template, /全部应检表已检查/)
  assert.match(template, /剩余应检表全已安排/)
  assert.doesNotMatch(template, /v-if="counts\.partialCompleted/)
  assert.match(template, /counts\.partialAssigned/)
  assert.match(template, /value="partial_completed"/)
})
test('schedule hides roster diagnostics and separates adjacent colored cells on desktop and mobile', () => {
  const template = panelSource.slice(0, panelSource.indexOf('<script setup>'))
  assert.doesNotMatch(template, /board\.roster_total|board\.excluded_stations|纳入设置由站点基础档案维护/)
  assert.match(template, /mode === 'annual'/, 'annual metering instructions remain visible')
  assert.match(panelSource, /border-bottom: 2px solid var\(--matrix-grid\)/)
  assert.match(panelSource, /border-right: 2px solid var\(--matrix-grid\)/)
  const mobile = panelSource.slice(panelSource.indexOf('@container (max-width: 760px)'))
  assert.match(mobile, /\.schedule-matrix \.station-row\s*\{[^}]*gap: 2px;[^}]*background: var\(--matrix-grid\)/)
  assert.match(mobile, /\.schedule-matrix\.online \.matrix-cell:last-child\s*\{\s*grid-column: 1 \/ -1;/)
  assert.match(panelSource, /\.schedule-matrix \.completed\s*\{\s*background: #d3f1df;/)
  assert.match(panelSource, /\.schedule-matrix \.assigned\s*\{\s*background: #ffe0df;/)
})
test('cached panels pause and abort when inactive; returning reuses fresh data and refreshes stale data', () => {
  const hooks = {}
  const calls = { load: 0, start: 0, pause: 0, abort: 0, close: 0 }
  const context = vm.createContext({
    active: false, online: { value: true }, navigator: { onLine: true },
    board: { value: null }, error: { value: '' }, loading: { value: true }, shelfSaving: {value:false},
    lastSyncedAt: 1000, serial: 0, switchTimer: 7, peopleSerial: 0, peopleController: null,
    Date: { now: () => 2000 }, clearTimeout: () => {},
    controller: { abort: () => calls.abort++ },
    polling: { start: () => calls.start++, pause: () => calls.pause++ },
    loadBoard: async () => { calls.load++ },
    closeCell: (force) => { assert.equal(force, true); calls.close++ },
    onActivated: (fn) => { hooks.activate = fn },
    onDeactivated: (fn) => { hooks.deactivate = fn },
  })
  vm.runInContext(
    panelSource.slice(panelSource.indexOf('onActivated(() =>'), panelSource.indexOf('onBeforeUnmount(() =>')),
    context,
  )
  hooks.activate()
  assert.equal(context.active, true)
  assert.equal(calls.load, 1)
  hooks.deactivate()
  assert.equal(context.active, false)
  assert.equal(context.loading.value, false)
  assert.equal(context.serial, 1)
  assert.deepEqual(calls, { load: 1, start: 1, pause: 1, abort: 1, close: 1 })
  context.board.value = { rows: [] }
  hooks.activate()
  assert.equal(calls.load, 1, 'a fresh cached board must not refetch on every tab switch')
  context.Date.now = () => 61000
  hooks.activate()
  assert.equal(calls.load, 2, 'a board at least one minute old must be checked again')
  context.shelfSaving.value = true
  hooks.activate()
  assert.equal(calls.load, 2, 'reactivating during dispatch must not race an old board response against the save')
  context.shelfSaving.value = false
  context.Date.now = () => 2000
  context.error.value = 'previous request failed'
  hooks.activate()
  assert.equal(calls.load, 3, 'reactivating an errored board must retry')
})

test('inactive panels cannot poll, including after network and visibility events', () => {
  let options
  const context = vm.createContext({
    active: false, disposed: false, document: { hidden: false },
    online: { value: true }, blocked: { value: false }, saving: { value: false }, shelfSaving: { value: false }, dialog: { value: null },
    loadBoard: () => {}, createAdaptivePolling: (value) => { options = value },
  })
  vm.runInContext(
    panelSource.slice(panelSource.indexOf('const polling ='), panelSource.indexOf('function visibilityChanged')),
    context,
  )
  assert.equal(options.canRun(), false)
  context.active = true
  assert.equal(options.canRun(), true)
  context.online.value = false
  assert.equal(options.canRun(), true, 'a failed connection must remain eligible for backoff retries')
  for (const ref of [context.blocked, context.saving, context.shelfSaving]) {
    ref.value = !ref.value
    assert.equal(options.canRun(), false)
    ref.value = !ref.value
  }
  context.document.hidden = true
  assert.equal(options.canRun(), false)
})

function boardLoader(initialBoard = null) {
  const payload = { success: true, rows: [], columns: [{ key: 'odor' }], shelf: [], period: { label: '第四季度' }, can_edit: true }
  const requests = []
  const context = vm.createContext({
    disposed: false, active: true, blocked: { value: false }, online: { value: false }, serial: 0,
    controller: null, AbortController, loading: { value: false }, error: { value: '' },
    board: { value: initialBoard }, shelf: { value: [] }, pickedShelf: { value: null },
    multiSelect: { value: false }, selectedCells: { value: [] }, selection: { value: null },
    currentCell: { value: null }, notice: { value: '' }, lastSyncedAt: 0,
    updatedTime: { value: '' }, region: { value: '' }, regions: { value: [] },
    draft: { value: { mode: 'offline', year: 2026, quarter: 4 } },
    coverageQuery: value => value, shelfHasCapacity: () => true, closeCell: () => {},
    scheduleBoardWire: 'shared-v1', unpackScheduleBoard,
    axios: { get: async (...args) => { requests.push(args); return { data: payload } } },
  })
  vm.runInContext(panelSource.slice(panelSource.indexOf('async function loadBoard()'), panelSource.indexOf('async function retryBoard()')), context)
  return { context, requests, payload, load: () => context.loadBoard() }
}

test('initial board request is attempted despite an offline hint and a successful empty board is valid', async () => {
  const { context, requests, payload, load } = boardLoader()
  assert.equal(await load(), true)
  assert.equal(requests.length, 1)
  assert.equal(requests[0][1].params.wire, 'shared-v1')
  assert.equal(context.board.value, payload)
  assert.equal(context.online.value, true)
  assert.equal(context.error.value, '')
  assert.equal(context.loading.value, false)
})

test('compact board restores inherited locks, empty fields and shared metadata without mutating the response', () => {
  const original = {
    columns: [{ key: 'site' }, { key: 'video' }],
    rows: [{ locked: true, cells: [{ status: 'completed', assignees: 0, plan_team: 1, revision: 3 }, { applicable: false, row_locked: false }] }],
    wire: { format: 'shared-v1', cell_defaults: { status: 'unassigned', assignees: [], applicable: true },
      reference_fields: ['assignees', 'plan_team'], shared: [[{ id: 7 }], { name: '外勤组' }] },
  }
  const before = structuredClone(original)
  const unpacked = unpackScheduleBoard(original)
  assert.deepEqual(unpacked.rows[0].cells, {
    site: { status: 'completed', assignees: [{ id: 7 }], applicable: true, row_locked: true, plan_team: { name: '外勤组' }, revision: 3 },
    video: { status: 'unassigned', assignees: [], applicable: false, row_locked: false },
  })
  assert.deepEqual(original, before)
  original.rows[0].cells[0].plan_team = 18
  assert.throws(() => unpackScheduleBoard(original), /排班数据不完整/)
})

test('connection errors retain the last board, disable edits and can recover without a browser online event', async () => {
  const previous = { rows: [{ station_name: '甲站' }] }
  const { context, load } = boardLoader(previous)
  context.axios.get = async () => { throw new Error('Network Error') }
  await assert.rejects(load())
  assert.equal(context.board.value, previous)
  assert.equal(context.online.value, false)
  assert.match(context.error.value, /排班表读取失败/)
  assert.equal(context.loading.value, false)
  const response = { success: true, rows: [], columns: [{ key: 'odor' }], period: {}, can_edit: false }
  context.axios.get = async () => ({ data: response })
  assert.equal(await load(), true)
  assert.equal(context.board.value, response)
  assert.equal(context.online.value, true)
  assert.equal(context.error.value, '')
})

test('malformed responses do not overwrite cached data; permission refusals clear it and block retries', async () => {
  const previous = { rows: [{ station_name: '甲站' }] }
  for (const data of [null, '<html>proxy error</html>', { success: true, rows: [] }, { success: true, rows: [], columns: [], period: {} }]) {
    const { context, load } = boardLoader(previous)
    context.axios.get = async () => ({ data })
    await assert.rejects(load())
    assert.equal(context.board.value, previous)
    assert.match(context.error.value, /排班数据不完整/)
  }
  for (const status of [401,403]) {
    const { context, load } = boardLoader(previous)
    let calls = 0
    context.axios.get = async () => { calls++; throw { response: { status, data: { error: '无权查看' } } } }
    await assert.rejects(load())
    assert.equal(context.blocked.value, true)
    assert.equal(context.board.value, null)
    assert.equal(await load(), undefined)
    assert.equal(calls, 1, 'permission refusals must not be retried')
  }
})

test('visibility and network hints probe the API without disabling a reachable cached board', () => {
  const calls = []
  const context = vm.createContext({ active: true, document: { hidden: false }, navigator: { onLine: false },
    online: { value: true }, polling: { start: () => calls.push('probe'), pause: () => calls.push('pause') } })
  vm.runInContext(panelSource.slice(panelSource.indexOf('function visibilityChanged()'), panelSource.indexOf('watch(\n  () => JSON.stringify(coverageQuery')), context)
  context.visibilityChanged()
  assert.equal(context.online.value, true)
  assert.deepEqual(calls, ['probe'])
  context.document.hidden = true
  context.visibilityChanged()
  context.active = false
  context.document.hidden = false
  context.visibilityChanged()
  assert.deepEqual(calls, ['probe','pause','pause'])
})

test('schedule has one active cached panel, all rows in page flow, and responsive cards without table scrollers', () => {
  const page = readFileSync(new URL('../src/views/inspection/InspectionScheduleView.vue', import.meta.url), 'utf8')
  assert.match(page, /<KeepAlive :max="3">/)
  assert.equal((page.match(/<InspectionSchedulePanel\b/g) || []).length, 1)
  assert.match(page, /:key="activeMode \+ ':' \+ refreshKey" :mode="activeMode"/)
  assert.match(page, /role="tablist"/)
  assert.match(panelSource, /role="tabpanel"/)
  assert.match(panelSource, /v-for="row in rows"/)
  assert.doesNotMatch(panelSource, /matrix-scroll|min-width: (?:1160|1030|780|630)px/)
  const layoutStyles = panelSource.slice(panelSource.indexOf('.schedule-panel {'), panelSource.indexOf('.schedule-cell-dialog {'))
  assert.doesNotMatch(layoutStyles, /overflow: (?:auto|scroll|hidden)|max-height:/)
  assert.match(layoutStyles, /top: calc\(var\(--schedule-sticky-top/)
  assert.match(panelSource, /@container \(max-width: 760px\)/)
})
