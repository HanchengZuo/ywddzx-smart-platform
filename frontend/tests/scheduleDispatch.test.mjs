import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import vm from 'node:vm'
import { parse, compileScript } from '@vue/compiler-sfc'
import { parse as parseJavascript } from '@babel/parser'
import { scheduleRowLocked, shelfHasCapacity } from '../src/utils/inspectionSchedule.js'
import { currentTeamDraft, movePreviewMember, canLeadFieldTeam } from '../src/utils/dailyTeamPreview.js'

const source = file => readFileSync(new URL('../src/' + file, import.meta.url), 'utf8')
for (const file of ['App.vue', 'components/InspectionSchedulePanel.vue', 'components/MeteringAnnualPlan.vue', 'components/DailyInspectionTeams.vue', 'components/StudentFieldLeaders.vue', 'components/AutomaticSchedule.vue', 'components/ScheduleTaskInbox.vue', 'components/TodayInspectionDispatch.vue', 'components/TransientNotice.vue', 'components/StaffDispatchDetails.vue', 'views/inspection/StaffAvailabilityView.vue']) {
  test(`${file}: the actual inline compiled render function is valid JavaScript`, () => {
    const { descriptor } = parse(source(file))
    const result = compileScript(descriptor, { id: file, inlineTemplate: true })
    assert.doesNotThrow(() => parseJavascript(result.content, { sourceType: 'module' }))
  })
}

test('dragging the current saved arrangement only creates a draft and does not write or notify', async () => {
  const calls = []
  const context = vm.createContext({
    draggingStudent: { value: 10 },
    selectedStudent: { value: null },
    editable: { value: true },
    preview: { value: null },
    saving: { value: false },
    loading: { value: false },
    error: { value: '' },
    success: { value: '' },
    context: {
      value: {
        day: '2026-10-20',
        revision: 4,
        current_token: 'evidence',
        people: [{ id: 10, available: true, position: '大学生' }],
        groups: [
          {
            name: '外勤甲组',
            mode: 'offline',
            leader_id: 2,
            members: [
              {
                id: 2,
                position: '管理人员',
                mode: 'offline',
                leader_id: 2,
                group_name: '外勤甲组',
              },
              { id: 10, position: '大学生', mode: 'offline', leader_id: 2, group_name: '外勤甲组' },
            ],
          },
          {
            name: '外勤乙组',
            mode: 'offline',
            leader_id: 3,
            members: [
              {
                id: 3,
                position: '管理人员',
                mode: 'offline',
                leader_id: 3,
                group_name: '外勤乙组',
              },
            ],
          },
        ],
      },
    },
    displayGroups: { value: [{ name: '外勤甲组', members: [{ id: 10, position: '大学生' }] }] },
    currentTeamDraft,
    movePreviewMember,
    warn: (message) => calls.push(message),
    axios: {
      post: async (url, body) => {
        calls.push({ url, body })
        return { data: { day: '2026-10-20', revision: 5 } }
      },
    },
    load: async () => calls.push('load'),
    emit: (...args) => calls.push(args),
    window: { dispatchEvent: () => calls.push('notify') },
    Event: class {},
    personLocked: () => false,
    groupLocked: () => false,
  })
  const script = source('components/DailyInspectionTeams.vue')
  vm.runInContext(
    script.slice(script.indexOf('async function dropStudent'), script.indexOf('let controller,')),
    context,
  )
  await context.dropStudent({ name: '外勤乙组', leader_id: 3 })
  assert.deepEqual(calls, [])
  assert.equal(context.preview.value.source, 'current')
  assert.equal(context.preview.value.token, 'evidence')
  assert.equal(context.preview.value.moves[0].person_id, 10)
  assert.equal(context.preview.value.moves[0].leader_id, 3)
  assert.equal(context.saving.value, false)
  assert.equal(context.draggingStudent.value, null)
})

test('a rejected draft move only displays a warning and does not reload or write', async () => {
  const calls = []
  const context = vm.createContext({
    draggingStudent: { value: 10 },
    selectedStudent: { value: null },
    editable: { value: true },
    preview: { value: null },
    saving: { value: false },
    loading: { value: false },
    error: { value: '' },
    context: { value: { day: '2026-10-20', revision: 1 } },
    displayGroups: { value: [{ name: '外勤甲组', members: [{ id: 10 }] }] },
    axios: {
      post: async () => {
        throw { response: { status: 409, data: { error: '已有站点派工' } } }
      },
    },
    load: async () => calls.push('reload'),
    emit: () => calls.push('saved'),
    personLocked: () => false,
    groupLocked: () => false,
    warn: (message) => calls.push(message),
    currentTeamDraft: () => ({}),
    movePreviewMember: () => {
      throw new Error('已有站点派工')
    },
  })
  const script = source('components/DailyInspectionTeams.vue')
  vm.runInContext(
    script.slice(script.indexOf('async function dropStudent'), script.indexOf('let controller,')),
    context,
  )
  await context.dropStudent({ name: '内勤视频组', leader_id: null })
  assert.deepEqual(calls, ['已有站点派工'])
  assert.equal(context.error.value, '')
})

test('automatic dispatch explains metering, coverage and road constraints without browser API keys or AI', () => {
  const script = source('components/AutomaticSchedule.vue')
  assert.match(script,/计量目标、季度覆盖和路网约束/)
  assert.match(script,/regional_coverage/)
  assert.match(script,/driving_seconds/)
  assert.match(script,/driving_meters/)
  assert.match(script,/按用时优化检查顺序/)
  assert.doesNotMatch(script,/cluster_max_km|组内站点最远直线距离/)
  assert.doesNotMatch(script,/route_km|SCHEDULE_ORIGIN|2-opt|建议路线排序/)
  assert.doesNotMatch(script,/AMap|Geocoder|scheduleOrigin|originError|deepseek/i)
  assert.match(script,/offlineCount = ref\(2\)/)
  assert.match(script,/onlineCount = ref\(3\)/)
})

test('personal inbox lives in desktop and mobile headers, not the page body', () => {
  const app = source('App.vue')
  const main = app.slice(app.indexOf('<main class="content">'), app.indexOf('</main>'))
  assert.doesNotMatch(main, /ScheduleTaskInbox/)
  assert.equal((app.match(/<ScheduleTaskInbox /g) || []).length, 2)
  assert.match(app, /scheduleAgenda.value = payload.schedule_agenda/)
})

test('smart batch apply requires explicit replacement and preserves adopted results in the modal', async () => {
  const calls=[]
  const saved={day:'2026-10-22',groups:[{station_id:1}],current_assignments:[{name:'外勤甲组',stations:[{station_id:1}]}]}
  const context=vm.createContext({
    AbortController,serial:0,controller:undefined,disposed:false,
    preview:{value:{groups:[{station_id:1}],token:'server-token'}},
    day:{value:'2026-10-22'},offlineCount:{value:2},onlineCount:{value:3},
    selectedDates:{value:['2026-10-22']},previews:{value:{'2026-10-22':{groups:[{station_id:1}],token:'server-token'}}},batchReady:{value:true},
    showDay: date => {context.preview.value=context.previews.value[date]},
    quotaSettings:{value:{offline_count:2,online_count:3,revision:0}},
    loading:{value:false},saving:{value:false},stale:{value:false},error:{value:''},savedNotice:{value:''},
    replaceConfirmed:{value:true},
    dialog:{value:{close(){throw Error('confirmation must not close the dialog')}}},
    emit:(event,data)=>calls.push({event,data}),window:{dispatchEvent(){}},Event:class{},
    axios:{post:async(url,body)=>{
      calls.push({url,body})
      return {data:{results:[saved]}}
    }},
  })
  const script=source('components/AutomaticSchedule.vue')
  vm.runInContext(script.slice(script.indexOf('async function createPreview()'),script.indexOf('onBeforeUnmount(() =>')),context)
  await context.confirm()
  assert.deepEqual(calls.filter(c=>c.body).map(c=>c.body.action),['confirm'])
  assert.equal(context.preview.value.current_assignments[0].name,'外勤甲组')
  assert.equal(context.preview.value.groups.length,1)
  assert.equal(calls[0].url,'/api/inspection-schedule/auto/batch')
  assert.equal(calls[0].body.tokens['2026-10-22'],'server-token')
  assert.equal(calls[0].body.replace_confirmed,true)
  assert.equal(context.replaceConfirmed.value,false)
  assert.match(context.savedNotice.value,/已采用 1 天/)
  assert.equal(context.saving.value,false)
  assert.equal(context.stale.value,true)
})

function dispatchHarness(mode = 'offline', fail = false) {
  const item = {id: 17, revision: 2, key: 'shelf:17', name: '外勤甲组', remaining: 2}
  const calls = []
  const keys = mode === 'offline' ? ['a','b','c','d','e','f'] : ['a','b','c']
  const context = vm.createContext({
    dragged: {value: null}, shelf: {value: [item]}, pickedShelf: {value: item.key},
    canEdit: {value: true}, loading: {value: false}, shelfSaving: {value: false}, saving: {value: false},
    props: {mode}, board: {value: {columns: keys.map(key => ({key})), board_token: 'server-token',today:'2026-10-20'}},
    draft: {value: {}}, scheduleCellEditable: c => c.status !== 'completed', coverageQuery: () => ({mode}),
    scheduleRowLocked,
    shelfHasCapacity,
    serial: 0, controller: undefined, polling: {pause() {}, start() {}}, disposed: false,
    selectedCells: {value: ['old']}, error: {value: ''}, updatedTime: {value: ''}, lastSyncedAt: 0,
    shelfOpen: {value: false}, notice: {value: ''},
    window: {confirm() { throw Error('drop must not confirm') }, dispatchEvent: () => calls.push('notify')}, Event: class {},
    axios: {post: async (url, body) => {
      calls.push({url,body})
      if (fail) throw {response: {status: 409, data: {error: '计划已变化'}}}
      return {data: {message: '保存成功',board: {rows: ['server-owned'],shelf: [
        {id: 18, key: 'shelf:18',name:'被替换组',remaining:1},
        {id: 19, key:'shelf:19',name:'已满组',remaining:0}]}}}
    }},
    retryBoard: async () => calls.push('reconcile'),
  })
  const script = source('components/InspectionSchedulePanel.vue')
  vm.runInContext(script.slice(script.indexOf('function targetCells'), script.indexOf('async function openBulk')), context)
  const row = {station_id: 2, station_name: '乙站', cells: Object.fromEntries(keys.map(key => [key,{status: 'assigned',revision:3,scheduled_date:'2026-10-20',assignees:[{id:2,display_name:'甲'}],plan_team:{name:'甲组'}}]))}
  return {context, calls, row, item}
}

test('field drop fills the whole unstarted row without confirmation and renders authoritative board/shelf immediately', async () => {
  const {context,calls,row} = dispatchHarness()
  await context.dropOn(row, {key: 'c'})
  assert.equal(calls[0].url, '/api/inspection-schedule/dispatch')
  assert.equal(calls[0].body.action, 'place')
  assert.equal(calls[0].body.shelf_id, 17)
  assert.equal(calls[0].body.cells.length, 6)
  assert.ok(calls[0].body.cells.every(c => c.station_id === 2))
  assert.equal(context.board.value.rows[0], 'server-owned')
  assert.equal(context.shelf.value[0].name, '被替换组')
  assert.equal(context.shelf.value.length, 1, 'exhausted cards cannot render even in a stale server response')
  assert.equal(context.pickedShelf.value, null)
  assert.equal(context.shelfSaving.value, false)
})

test('dragging any field cell into shelf submits entire row even if first cell has no assignment', async () => {
  const {context,calls,row} = dispatchHarness()
  row.cells.a.status = 'unassigned'; row.cells.a.assignees = []
  const data = new Map()
  const event = {preventDefault() {},dataTransfer:{setData:(k,v) => data.set(k,v),getData:k => data.get(k)}}
  context.startAssignmentDrag(event,row,{key:'d'})
  context.dragged.value = null // Browser dragend/re-render must not lose the payload.
  await context.stageDragged(event)
  assert.equal(calls[0].body.action, 'park')
  assert.equal(calls[0].body.cells.length, 6)
  assert.equal(context.shelfOpen.value, true)
})

test('video drop targets all three columns; clear sends server board token, not filtered rows', async () => {
  const {context,calls,row} = dispatchHarness('online')
  await context.dropOn(row,{key:'c'})
  assert.equal(calls[0].body.cells.length, 3)
  assert.deepEqual(Array.from(calls[0].body.cells,c=>c.column_key),['a','b','c'])
  context.board.value.board_token = 'latest'
  await context.clearToday()
  const clear = calls.find(c => c.body?.action === 'clear_today')
  assert.equal(clear.body.action, 'clear_today')
  assert.equal(clear.body.board_token, 'latest')
  assert.equal(clear.body.cells, undefined)
  assert.equal(context.shelf.value[0].id,18,'clear renders the returned waiting cards')
  assert.equal(context.shelfOpen.value,true,'clear opens the waiting shelf for immediate redispatch')
})

test('clear-today UI preserves waiting cards and requires plans in the table', () => {
  const panel=source('components/InspectionSchedulePanel.vue')
  assert.match(panel,/:disabled="loading \|\| shelfSaving \|\| !hasTodayPlans \|\| !canEdit"/)
  assert.match(panel,/一键清空只将今日可调度且未开始的派工转入本区，已产生记录的表与原有待选安排保留/)
  assert.doesNotMatch(panel,/一键清空今日排班也会清空本区/)
})

test('one completed video item locks the whole row against drag and drops', async () => {
  const {context,calls,row} = dispatchHarness('online')
  row.cells.a.status = 'completed'
  const data = new Map()
  let prevented=false
  const event = {preventDefault(){prevented=true},dataTransfer:{setData:(k,v)=>data.set(k,v),getData:k=>data.get(k)}}
  context.startAssignmentDrag(event,row)
  await context.stageDragged(event)
  assert.equal(prevented,true)
  assert.equal(calls.length,0)
  await context.dropOn(row,event)
  assert.equal(calls.length,0)
  assert.match(context.notice.value,/整行已锁定/)
})

test('dispatch accepts future rows and preserves each cell date but rejects past rows', () => {
  for (const mode of ['offline','online']) {
    const {context,calls,row} = dispatchHarness(mode)
    row.cells.b.scheduled_date = '2026-10-21'
    let prevented = false
    const event={preventDefault() {prevented=true},dataTransfer:{setData(){}}}
    context.startAssignmentDrag(event,row)
    assert.equal(prevented,false)
    assert.equal(context.dragged.value.kind,'plan')
    assert.equal(calls.length,0)
    assert.equal(row.cells.a.assignees.length,1)
    row.cells.b.scheduled_date='2026-10-19'
    context.startAssignmentDrag(event,row)
    assert.equal(prevented,true)
  }
})

test('failed dispatch reconciles rather than inventing or deleting a shelf card', async () => {
  const {context,calls,row,item} = dispatchHarness('offline',true)
  await context.dropOn(row,{key:'a'})
  assert.equal(context.shelf.value[0], item)
  assert.equal(context.notice.value, '计划已变化')
  assert.equal(calls[1], 'reconcile')
  assert.equal(context.shelfSaving.value, false)
})

test('zero-capacity or vanished shelf cards cannot start dragging or be dropped from stale payloads', async () => {
  for (const remaining of [0,-1,undefined]) {
    const {context,calls,row,item}=dispatchHarness()
    item.remaining=remaining
    let prevented=false
    context.startShelfDrag({preventDefault(){prevented=true}},item)
    assert.equal(prevented,true)
    context.dragged.value={...item,remaining:2,kind:'shelf'}
    await context.dropOn(row)
    assert.equal(calls.length,0)
    assert.match(context.notice.value,/无剩余待派/)
    assert.equal(context.pickedShelf.value,null)
    assert.equal(context.dragged.value,null)
  }
  const {context,calls,row,item}=dispatchHarness('online')
  context.dragged.value={...item,kind:'shelf'}
  context.shelf.value=[]
  await context.dropOn(row)
  assert.equal(calls.length,0)
})

test('daily grouping remains disabled while any roster member is unconfirmed', () => {
  const script = source('components/DailyInspectionTeams.vue')
  const context = vm.createContext({ canLeadFieldTeam })
  vm.runInContext(script.slice(script.indexOf('const dayReady ='),script.indexOf('const batchReady ='))+';globalThis.check=dayReady',context)
  const session={context:{working:true,unconfirmed:['甲'],people:[{id:2,position:'管理人员'}]},managerModes:{2:'offline'}}
  assert.equal(context.check(session),false)
  session.context.unconfirmed=[]
  assert.equal(context.check(session),true)
  session.context.people.push({ id: 10, position: '大学生', staff_student_leader: true })
  assert.equal(context.check(session),false)
  session.managerModes[10]='auto'
  assert.equal(context.check(session),true)
})
