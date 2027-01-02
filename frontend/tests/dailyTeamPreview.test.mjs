import { useDataGrid } from '../src/composables/useDataGrid.js'
import test from 'node:test'
import assert from 'node:assert/strict'
import vm from 'node:vm'
import { readFileSync } from 'node:fs'
import { computed, reactive, ref } from 'vue'
import { personnelApplyPlan } from '../src/utils/datedPlans.js'
import {
  movePreviewStudent,
  movePreviewMember,
  currentTeamDraft,
  canLeadFieldTeam,
  isFieldLeader,
} from '../src/utils/dailyTeamPreview.js'

test('generate and adopt remain consecutive footer actions, outside the rotation panel', () => {
  const markup = readFileSync(new URL('../src/components/DailyInspectionTeams.vue', import.meta.url), 'utf8').split('</template>\n<script setup>')[0]
  const [body, footer] = markup.split('<footer>')
  assert.doesNotMatch(body, /@click="createPreview"/)
  assert.match(footer, /@click="createPreview"[^]*?<\/button>\s*<button[^>]*@click="confirm"/)
})

test('unassigned managers default to field duty regardless of history, without overriding saves or actuals', () => {
  const source = readFileSync(new URL('../src/components/DailyInspectionTeams.vue', import.meta.url), 'utf8')
  const script = vm.createContext({ canLeadFieldTeam, isFieldLeader })
  vm.runInContext(source.slice(source.indexOf('function lockedMode('), source.indexOf('function activateDay(')), script)
  const manager = (id, extras) => ({ id, position: '管理人员', ...extras })
  const data = {
    people: [manager(1), manager(2), manager(3, { execution_modes: ['online'] }), { id: 4, position: '大学生' },
      ...[5, 6, 7].map(id => ({ id, position: '大学生', staff_student_leader: true }))],
    groups: [{ members: [{ id: 2, mode: 'online' }, { id: 6, mode: 'offline', leader_id: 1 }, { id: 7, mode: 'offline', leader_id: 7 }] }],
    rotation: { people: [{ id: 1, preferred: 'online' }] },
  }
  assert.deepEqual({ ...script.initialSession(data).managerModes }, { 1: 'offline', 2: 'online', 3: 'online', 5: 'offline', 6: 'auto', 7: 'offline' })
})

test('attendance headers toggle numeric sort while preserving the original order of ties and source rows', () => {
  const source = readFileSync(new URL('../src/components/DailyInspectionTeams.vue', import.meta.url), 'utf8')
  const people = [{ id: 1, offline: 26, online: 2 }, { id: 2, offline: 7, online: 10 },
    { id: 3, offline: 7, online: 0 }, { id: 4, offline: 3, online: 7 }]
  const script = vm.createContext({ ref, useDataGrid, rotation: ref({ people }) })
  vm.runInContext(source.slice(source.indexOf('const rotationTableWrap'), source.indexOf('const rotationById')) +
    '\n globalThis.rows = () => rotationGrid.rows.map(row => row.id); globalThis.sortRotationRows = key => rotationGrid.columns.find(c => c.id === key).toggleSorting();', script)
  assert.deepEqual(script.rows(), [1, 2, 3, 4])
  script.sortRotationRows('offline')
  assert.deepEqual(script.rows(), [4, 2, 3, 1])
  script.sortRotationRows('offline')
  assert.deepEqual(script.rows(), [1, 2, 3, 4])
  script.sortRotationRows('online')
  assert.deepEqual(script.rows(), [3, 1, 4, 2])
  script.sortRotationRows('online')
  assert.deepEqual(script.rows(), [2, 4, 1, 3])
  assert.deepEqual(people.map(row => row.id), [1, 2, 3, 4])
})

function fixture() {
  const leader = (id) => ({
    id,
    display_name: '管理' + id,
    position: '管理人员',
    mode: 'offline',
    leader_id: id,
    group_name: '外勤管理' + id + '组',
  })
  const student = {
    id: 10,
    display_name: '学生甲',
    position: '大学生',
    mode: 'offline',
    leader_id: 1,
    group_name: '外勤管理1组',
  }
  const preview = {
    seed: 'seed',
    token: 'token',
    groups: [
      { name: '外勤管理1组', mode: 'offline', leader_id: 1, members: [leader(1), student] },
      { name: '外勤管理2组', mode: 'offline', leader_id: 2, members: [leader(2)] },
    ],
  }
  return {
    preview,
    people: [leader(1), leader(2), student].map((p) => ({
      ...p,
      available: true,
      station_modes: [],
      actual_modes: [],
    })),
  }
}

test('student qualification is read from the roster; revocation preserves a saved group but prevents re-creating it', () => {
  const { preview, people } = fixture()
  const member = { id: 11, display_name: '学生乙', position: '大学生', available: true, station_modes: [] }
  preview.unassigned_people = [member]
  const qualified = [...people.map(p => p.id === 10 ? { ...p, staff_student_leader: true } : p), member]
  assert.throws(() => movePreviewMember(preview, people, 10, 10), /带队资格/)
  const led = movePreviewMember(preview, qualified, 10, 10)
  assert.equal(led.groups.find(g => g.leader_id === 10).name, '外勤学生甲组')
  const revoked = [...people, member]
  const joined = movePreviewMember(led, revoked, 11, 10)
  assert.deepEqual(joined.groups.find(g => g.leader_id === 10).members.map(p => p.id), [10, 11])
  const dissolved = movePreviewMember(joined, revoked, 10, null)
  assert.ok(!dissolved.groups.some(g => g.leader_id === 10))
  assert.deepEqual(dissolved.groups.find(g => g.mode === 'online').members.map(p => p.id), [10, 11])
  assert.throws(() => movePreviewMember(dissolved, revoked, 10, 10), /带队资格/)
})

test('both preview move paths allow adding a sixth person without mutating the draft', () => {
  const { preview, people } = fixture()
  const target = preview.groups[1]
  for (let id = 11; id <= 14; id++)
    target.members.push({ id, leader_id: 2, group_name: target.name, mode: 'offline', position: '大学生' })
  for (const move of [movePreviewMember, movePreviewStudent]) {
    assert.equal(move(preview, people, 10, 2).groups.find(g => g.leader_id === 2).members.length, 6)
  }
  assert.equal(target.members.length, 5)
})

test('current saved Vue reactive groups can become a draft without cloning proxies or mutating state', () => {
  const { preview, people } = fixture()
  const context = reactive({ ...preview, current_token: 'token-current', revision: 2 })
  const draft = currentTeamDraft(context)
  const changed = movePreviewMember(draft, people, 1, null)
  assert.equal(changed.source, 'current')
  assert.equal(changed.token, 'token-current')
  assert.equal(context.groups[0].members.length, 2)
  assert.equal(changed.groups.some(g => g.leader_id === 1), false)
})

test('manager can dissolve a field team into video and restore only their own team', () => {
  const { preview, people } = fixture()
  const original = structuredClone(preview)
  const moved = movePreviewMember(preview, people, 1, null)
  assert.deepEqual(preview, original)
  assert.equal(
    moved.groups.some((g) => g.leader_id === 1),
    false,
  )
  assert.deepEqual(
    moved.groups.find((g) => g.mode === 'online').members.map((p) => p.id),
    [1, 10],
  )
  assert.deepEqual(moved.moves, [{ person_id: 1, leader_id: null }])
  const restored = movePreviewMember(moved, people, 1, 1)
  assert.deepEqual(
    restored.groups.find((g) => g.leader_id === 1).members.map((p) => p.id),
    [1],
  )
  assert.throws(() => movePreviewMember(preview, people, 1, 2), /一位督导组管理人员/)
})

test('current draft preserves original evidence; dispatched source and target or busy/actual members cannot change', () => {
  const { preview, people } = fixture()
  const context = { ...preview, current_token: 'saved-token', day: '2026-10-22', revision: 4 }
  const draft = currentTeamDraft(context)
  assert.equal(draft.source, 'current')
  assert.equal(draft.token, 'saved-token')
  const moved = movePreviewMember(draft, people, 10, 2)
  assert.deepEqual(context.groups, preview.groups)
  assert.deepEqual(moved.moves, [{ person_id: 10, leader_id: 2 }])
  for (const idx of [0, 1]) {
    const locked = structuredClone(draft)
    locked.groups[idx].dispatch_locked = true
    assert.throws(() => movePreviewMember(locked, people, 10, 2), /派工/)
  }
  assert.throws(
    () =>
      movePreviewMember(
        draft,
        people.map((p) => ({ ...p, available: false })),
        1,
        null,
      ),
    /有空/,
  )
  const actual = people.map((p) =>
    p.id === 10 ? { ...p, actual_modes: [{ mode: 'offline' }] } : p,
  )
  assert.throws(() => movePreviewMember(draft, actual, 1, null), /实绩/)
})

test('preview moves preserve evidence and participants without mutating the original; video can be empty initially', () => {
  const { preview, people } = fixture()
  const original = structuredClone(preview)
  const moved = movePreviewStudent(preview, people, 10, 2)
  assert.deepEqual(preview, original)
  assert.equal(moved.token, 'token')
  assert.equal(moved.seed, 'seed')
  assert.equal(moved.student_leaders['10'], 2)
  assert.equal(moved.groups.find((g) => g.leader_id === 2).members.length, 2)
  assert.deepEqual(
    moved.groups.map((g) => g.name),
    preview.groups.map((g) => g.name),
    'drop targets must not jump to new positions after a move',
  )
  assert.equal(moved.groups.find((g) => g.leader_id === 2).members[0].id, 2, 'leader remains first')
  const video = movePreviewStudent(moved, people, 10, null)
  assert.equal(video.groups.find((g) => g.mode === 'online').members[0].id, 10)
  assert.deepEqual(video.student_leaders, { 10: null })
  const back = movePreviewStudent(video, people, 10, 1)
  assert.deepEqual(
    back.groups.flatMap((g) => g.members.map((p) => p.id)).sort((a, b) => a - b),
    [1, 2, 10],
  )
  assert.equal(back.groups.find((g) => g.leader_id === 1).members.length, 2)
})

test('preview refuses managers, busy/missing students, invalid leaders and cross-mode actual/plan conflicts', () => {
  const { preview, people } = fixture()
  assert.throws(() => movePreviewStudent(preview, people, 1, 2), /督导组组员/)
  assert.throws(() => movePreviewStudent(preview, people, 999, 2), /督导组组员/)
  assert.throws(() => movePreviewStudent(preview, people, 10, 999), /带队/)
  assert.throws(
    () =>
      movePreviewStudent(
        preview,
        people.map((p) => ({ ...p, available: false })),
        10,
        2,
      ),
    /有空/,
  )
  for (const property of ['station_modes', 'actual_modes']) {
    const locked = people.map((p) =>
      p.id !== 10
        ? p
        : {
            ...p,
            [property]:
              property === 'station_modes' ? ['offline'] : [{ mode: 'offline', count: 1 }],
          },
    )
    if(property === 'actual_modes') assert.throws(() => movePreviewStudent(preview, locked, 10, null), /巡检实绩/)
    else assert.equal(movePreviewStudent(preview, locked, 10, null).student_leaders['10'], null)
    assert.equal(movePreviewStudent(preview, locked, 10, 2).student_leaders['10'], 2)
  }
})

test('unstarted field groups receive returned-free members without mutating saved groups', () => {
  const { preview, people } = fixture()
  const free={id:20,display_name:'重新有空',position:'大学生',available:true,station_modes:[],actual_modes:[]}
  const context=reactive({...preview,current_token:'current',unassigned_people:[free]})
  context.groups[0].has_dispatch=true
  context.groups[0].dispatch_locked=false
  const draft=currentTeamDraft(context)
  const joined=movePreviewMember(draft,[...people,free],20,1)
  assert.equal(joined.groups[0].members.length,3)
  assert.equal(joined.unassigned_people.length,0)
  assert.equal(context.unassigned_people.length,1)
  assert.equal(context.groups[0].members.length,2)
  assert.deepEqual(joined.moves,[{person_id:20,leader_id:1}])
  const video=movePreviewMember(currentTeamDraft(context),[...people,free],20,null)
  assert.equal(video.groups.find(g=>g.mode==='online').members[0].id,20)
  const locked=currentTeamDraft(context)
  locked.groups[0].dispatch_locked=true
  assert.throws(()=>movePreviewMember(locked,[...people,free],20,1),/派工/)
  assert.throws(()=>movePreviewMember(draft,people,20,1),/有空/)
})

test('pending field and video plans allow transfers, while executed task modes remain protected', () => {
  const {preview,people}=fixture()
  const field=people.map(p=>p.id===10?{...p,station_modes:['offline']}:p)
  assert.equal(movePreviewMember(preview,field,10,2).moves[0].leader_id,2)
  assert.equal(movePreviewMember(preview,field,10,null).moves[0].leader_id,null)
  const video=people.map(p=>p.id===10?{...p,station_modes:['online']}:p)
  assert.equal(movePreviewMember(preview,video,10,2).moves[0].leader_id,2)
  const executed=people.map(p=>p.id===10?{...p,execution_modes:['online']}:p)
  assert.throws(()=>movePreviewMember(preview,executed,10,2),/实绩/)
})

test('an unstarted dispatched leader can leave and their draft team dissolves without mutating saved intent', () => {
  const {preview,people}=fixture()
  preview.groups[0].has_dispatch=true
  preview.groups[0].members.forEach(p=>{p.field_dispatched=true;p.dispatch_locked=false})
  const changed=movePreviewMember(preview,people,1,null)
  assert.ok(!changed.groups.some(g=>g.leader_id===1))
  assert.deepEqual(changed.groups.find(g=>g.mode==='online').members.map(p=>p.id),[1,10])
  assert.equal(preview.groups[0].members.length,2)
})

test('unrelated released records do not veto unstarted video-to-field moves, but server execution locks do', () => {
  const {preview,people}=fixture()
  const source=preview.groups[0].members.find(p=>p.id===10)
  source.mode='online';source.leader_id=null;source.group_name='内勤视频组'
  preview.groups[0].members=preview.groups[0].members.filter(p=>p.id!==10)
  preview.groups.push({name:'内勤视频组',mode:'online',leader_id:null,members:[source]})
  const released=people.map(p=>p.id===10?{...p,station_modes:['online'],actual_modes:[{mode:'online'}],execution_modes:[]}:p)
  assert.equal(movePreviewMember(preview,released,10,2).groups.find(g=>g.leader_id===2).members.length,2)
  source.dispatch_locked=true;source.lock_reason='派工后已登记对应视频巡检实绩'
  assert.throws(()=>movePreviewMember(preview,released,10,2),/实绩/)
})

test('the preview drop handler makes no request or successful-save event until confirm, with drag data fallback', async () => {
  const { preview, people } = fixture()
  const context = vm.createContext({
    draggingStudent: { value: null },
    selectedStudent: { value: null },
    editable: { value: true },
    loading: { value: false },
    saving: { value: false },
    preview: { value: preview },
    error: { value: '' },
    success: { value: '' },
    context: { value: { people } },
    displayGroups: { value: preview.groups },
    movePreviewMember,
    currentTeamDraft,
    axios: {
      post: () => {
        throw new Error('must not save a preview')
      },
    },
    emit: () => {
      throw new Error('must not emit saved')
    },
    personLocked: () => false,
    groupLocked: () => false,
  })
  const source = readFileSync(
    new URL('../src/components/DailyInspectionTeams.vue', import.meta.url),
    'utf8',
  )
  vm.runInContext(
    source.slice(source.indexOf('async function dropStudent'), source.indexOf('let controller,')),
    context,
  )
  await context.dropStudent(preview.groups[1], { dataTransfer: { getData: () => '10' } })
  assert.deepEqual(JSON.parse(JSON.stringify(context.preview.value.moves)), [
    { person_id: 10, leader_id: 2 },
  ])
  assert.equal(context.preview.value.token, 'token')
  assert.equal(context.selectedStudent.value, null)
  assert.equal(context.saving.value, false)
})

test('batch adoption sends per-date choices and tokens, then refreshes without closing', async () => {
  const { preview, people } = fixture()
  const moved = { ...movePreviewMember(preview, people, 10, null), source: 'generated' },
    calls = []
  const context = vm.createContext({
    editable: { value: true },
    saving: { value: false },
    loading: { value: false },
    preview: { value: moved },
    error: { value: '' },
    success: { value: '' },
    context: { value: { day: '2026-10-20', revision: 4 } },
    managerModes: { value: { 1: 'offline', 2: 'offline' } },
    selectedDates: { value: ['2026-10-20'] }, activeDay: { value: '2026-10-20' }, sessions: { value: {} },
    batchAdoptable: { value: true }, personnelApplyPlan,
    saveActive: () => { context.sessions.value['2026-10-20'] = { context: context.context.value, preview: moved } },
    initialSession: data => ({ context: data, preview: null }),
    activateDay: day => { context.context.value = context.sessions.value[day].context; context.preview.value = null },
    disposed: false,
    load: async () => calls.push('reload'),
    window: { dispatchEvent() {} },
    Event: class {},
    emit: (...args) => calls.push(args),
    axios: {
      post: async (url, body) => {
        calls.push({ url, body })
        return { data: { results: [{ day: '2026-10-20', groups: moved.groups }] } }
      },
    },
  })
  const source = readFileSync(
    new URL('../src/components/DailyInspectionTeams.vue', import.meta.url),
    'utf8',
  )
  vm.runInContext(
    source.slice(source.indexOf('async function submit'), source.indexOf('function confirm()')),
    context,
  )
  await context.submit()
  const body = JSON.parse(JSON.stringify(calls[0].body))
  assert.equal(body.action, 'apply')
  const plan = body.plans[0]
  assert.equal(plan.source, 'generated')
  assert.deepEqual(plan.moves, [{ person_id: 10, leader_id: null }])
  assert.equal(plan.seed, 'seed')
  assert.equal(plan.token, 'token')
  assert.equal(plan.groups, undefined)
  assert.equal(plan.revision, 4)
  assert.equal(calls[1][0], 'saved')
  assert.equal(context.preview.value, null)
})
