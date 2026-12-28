<template>
  <button type="button" class="staff-head-button staff-head-button--primary" aria-haspopup="dialog" @click="open">
    {{ canEdit ? '一键安排巡检' : '查看巡检分组' }}
  </button>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="team-dialog"
      aria-labelledby="daily-team-title"
      @cancel.prevent="close"
      @click="backdrop"
    >
      <header>
        <div>
          <small>DAILY INSPECTION TEAMS</small>
          <h3 id="daily-team-title">
            巡检安排 <span>{{ activeDay || '选择日期' }}</span>
          </h3>
        </div>
        <button type="button" :disabled="saving" aria-label="关闭巡检安排" @click="close">
          ×
        </button>
      </header>
      <TransientNotice
        :message="warningToast"
        :sequence="warningSequence"
        @dismiss="warningToast = ''"
      />
      <div class="team-body">
        <PlanningDateSelection title="选择安排日期" :model-value="selectedDates" :options="dateOptions" :disabled="loading || saving" @update:model-value="selectDates" />
        <nav v-if="selectedDates.length > 1" class="planning-day-tabs" aria-label="逐日配置巡检方案">
          <button v-for="date in selectedDates" :key="date" type="button" :class="{ active: activeDay === date }" :disabled="loading || saving" @click="activateDay(date)">
            {{ date }}<small>{{ sessionFor(date)?.preview ? '待采用草案' : sessionFor(date)?.context?.updated_at ? '已保存安排' : '待确定分工' }}</small>
          </button>
        </nav>
        <details class="planning-help"><summary>安排规则与实绩保护</summary><p class="method">
          今天及未来工作日默认有空，保留已设置的没空及原因；仅安排参与巡检排班且有空的人员。上海时间
          17:00
          前的当日记录不影响档期展示；但外勤组任一成员或视频检查人在派工后登记了对应任务的巡检记录，将立即锁定相关人员。尚未开工即使已派站也可调组或在档期表标记没空：普通外勤成员退出不影响原组站点任务；带队人离开则解散原组、撤下原组计划，督导组组员转内勤待分配。内勤转出或没空会撤下其所选日期的整站视频任务。采用后统一同步排班与个人待办，历史记录保留。外勤由督导组管理人员或取得资格的督导组组员带队，每组至少1人持准驾证，人数不设上限。
        </p></details>
        <p v-if="loading" role="status" class="empty">正在核对所选日期档期与已有安排…</p>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <template v-if="context">
          <p v-if="!context.working" class="warning">该日不是已发布的工作日，不能新安排巡检。</p>
          <p v-if="!context.people.length" class="warning">该日没有有空且账号匹配的人员，请取消选择该日期，或先调整人员档期。</p>
          <details
            v-if="editable && context.working"
            class="planning-stage manager-step"
            :open="!(preview?.groups || context.groups).length"
          >
            <summary class="step-heading">
              <b>01</b>
              <div class="step-copy">
                <strong>确定带队人员分工</strong
                ><small
                  >该日有空的 {{ managers.length }} 位带队人员 · 共
                  {{ students.length }} 位督导组组员</small
                >
              </div>
              <span class="stage-status" :class="{ ready: managersAssigned === managers.length }">
                {{ managers.length ? `已选 ${managersAssigned} / ${managers.length}` : '无带队人员' }}
              </span>
              <span class="stage-chevron" aria-hidden="true"></span>
            </summary>
            <div class="manager-rows">
              <div v-for="person in managers" :key="person.id" class="manager-row">
              <div>
                <strong
                  >{{ person.display_name }}
                  <em v-if="person.staff_student_leader" class="permit-tag">督导组组员带队</em>
                  <em v-if="person.has_driving_permit" class="permit-tag">准驾证</em></strong
                ><small v-if="lockedMode(person)"
                  >对应{{
                    lockedMode(person) === 'offline' ? '现场' : '视频'
                  }}任务已有实绩，不可冲突</small
                ><small v-else-if="fieldDispatched(person)"
                  >生成时保留已派站外勤组；可在下方拖动调整</small
                >
                <small v-else-if="rotationById[person.id]?.preferred" class="rotation-hint">
                  轮换建议：{{ modeName(rotationById[person.id].preferred) }}，可手动调整
                </small>
              </div>
              <select
                v-model="managerModes[person.id]"
                :disabled="loading || saving || personLocked(person) || fieldDispatched(person)"
                :aria-label="person.display_name + '所选日期巡检方式'"
                @change="invalidate"
              >
                <option value="">请选择分工</option>
                <option value="offline" :disabled="lockedMode(person) === 'online'">
                  现场巡检 · 带队
                </option>
                <option value="online" :disabled="lockedMode(person) === 'offline'">
                  视频巡检 · 内勤
                </option>
                <option v-if="person.staff_student_leader" value="auto">参与轮换 · 不带队</option>
              </select>
              </div>
              <p v-if="!managers.length" class="warning">该日没有可新编组的带队人员。已派站的外勤组仍会保留。</p>
              <p v-else class="manager-note">尚未安排的带队人员默认现场带队，可改为视频巡检；获准带队的督导组组员也可按轮换安排、不带队。</p>
            </div>
          </details>
          <section v-if="rotation && editable && context.working" class="planning-stage rotation-panel" aria-labelledby="daily-rotation-title">
            <header class="step-heading">
              <b>02</b>
              <div class="step-copy">
                <h4 id="daily-rotation-title">内外勤均衡算法</h4>
                <small>回看 {{ rotation.lookback }} 天 · {{ rotation.start }} 至 {{ rotation.end }}</small>
              </div>
              <span class="stage-status" :class="{ ready: rotation.ran }">
                {{ rotation.ran ? '算法已运行' : '尚未运行' }}
              </span>
            </header>
            <div class="rotation-content">
              <div class="rotation-sources">
                <article class="field-source">
                  <strong>外勤 · 巡检记录与派站名单</strong>
                  <p>本人有现场记录，或当天在外勤站点派工名单中，均计外勤。只分组未派站不计。</p>
                </article>
                <article class="video-source">
                  <strong>内勤 · 本人确认完成的记录</strong>
                  <p>按本人参与且已确认完成的视频巡检记录统计，仅派工不计。</p>
                </article>
              </div>
              <p class="rotation-rule"><b>轮换规则</b> 同人、同日、同方式只计 1 天。外勤天数减内勤天数，差值越小越优先外勤。先保障带队、准驾和实绩约束，外勤每组尽量达到 {{ rotation.field_team_target }} 人（含带队人），人数不足时可少于此人数。</p>
              <div class="rotation-toolbar">
                <p role="status">{{ rotation.ran ? rotationSummary : batchReady ? '分工已就绪，可以生成草案。' : '请先完成所选日期的带队人员分工。' }}</p>
                <button v-if="preview?.source === 'generated'" type="button" @click="showPlan">查看方案 ↓</button>
              </div>
              <details class="rotation-details">
                <summary>
                  <strong>个人出勤与轮换明细</strong>
                  <span>{{ rotation.people.length }} 人</span>
                  <span class="stage-chevron" aria-hidden="true"></span>
                </summary>
                <p v-if="rotation.ran && preview?.moves?.length" class="rotation-caption">明细保留算法生成时的结果，手动调整以第 03 步方案为准。</p>
                <div ref="rotationTableWrap" class="rotation-table-wrap">
                  <table class="rotation-table">
                    <thead>
                      <tr>
                        <th scope="col">人员</th>
                        <th v-for="column in rotationSortColumns" :key="column.key" scope="col"
                          :aria-sort="rotationSort.key === column.key ? rotationSort.direction : undefined">
                          <button type="button" class="rotation-sort-button"
                            :aria-label="`${column.label}天数，点击${nextRotationDirection(column.key) === 'ascending' ? '升序' : '降序'}排列`"
                            @click="sortRotationRows(column.key)">
                            {{ column.label }}
                            <span aria-hidden="true">{{ rotationSort.key !== column.key ? '↕' : rotationSort.direction === 'ascending' ? '↑' : '↓' }}</span>
                          </button>
                        </th>
                        <th scope="col">轮换倾向</th>
                        <th scope="col">{{ rotation.ran ? '生成分工' : '安排规则' }}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr v-for="row in displayedRotationRows" :key="row.id">
                        <th scope="row">{{ row.name }}</th>
                        <td><strong>{{ row.offline }}</strong> 天<small v-if="row.dispatch_only" class="dispatch-count">派工补计 {{ row.dispatch_only }} 天</small></td>
                        <td><strong>{{ row.online }}</strong> 天</td>
                        <td><span class="rotation-preference" :class="row.preferred">{{ rotationPreference(row) }}</span></td>
                        <td><strong v-if="row.proposed">{{ modeName(row.proposed) }}</strong><small>{{ rotationBasis(row) }}</small></td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              </details>
            </div>
          </section>
          <section class="planning-stage result-step" aria-labelledby="daily-team-plan">
            <div class="step-heading">
              <b v-if="editable && context.working">03</b>
              <div class="step-copy">
                <h4 id="daily-team-plan" ref="planHeading" tabindex="-1">巡检方案</h4>
                <small>{{
                  preview
                    ? '仅为草案 · 调整不自动生效，采用后覆盖所选日期安排'
                    : context.updated_at
                      ? context.updated_by_name + ' · ' + context.updated_at + ' 保存'
                      : '所选日期尚未安排分组'
                }}</small>
              </div>
              <span class="stage-status" :class="{ ready: context.updated_at && !preview }">
                {{ preview ? '待采用草案' : context.updated_at ? '当前生效' : '尚未分组' }}
              </span>
            </div>
            <div class="plan-content">
            <p v-if="success" class="applied-notice" role="status">{{ success }}</p>
            <section
              v-if="unassignedPeople.length"
              class="unassigned-personnel"
              aria-label="待编组人员"
            >
              <header>
                <div>
                  <strong
                    >有空待编组 <span>{{ unassignedPeople.length }} 人</span></strong
                  >
                  <p>
                    来自所选日期档期中有空、尚未编组且没有站点派工的人员。{{
                      editable ? '可拖动或点击姓名加入下方分组。' : '当前为只读查看。'
                    }}
                  </p>
                </div>
              </header>
              <div class="member-tags">
                <button
                  v-for="person in unassignedPeople"
                  :key="person.id"
                  type="button"
                  :draggable="editable && !loading && !saving"
                  :disabled="!editable || loading || saving"
                  :aria-label="person.display_name + '，待编组，点击或拖动加入分组'"
                  :class="{ selected: selectedStudent === person.id }"
                  :aria-pressed="selectedStudent === person.id"
                  @dragstart="startStudentDrag($event, person)"
                  @dragend="draggingStudent = null"
                  @click="selectedStudent = selectedStudent === person.id ? null : person.id"
                >
                  {{ person.display_name }}<small>{{ person.position === '管理人员' ? '督导组管理人员' : '督导组组员' }}</small
                  ><small v-if="person.has_driving_permit" class="permit-tag">准驾</small>
                </button>
              </div>
            </section>
            <div v-if="displayGroups.length" class="team-groups">
              <article
                v-for="group in displayGroups"
                :key="group.name"
                :class="[group.mode, { 'drop-active': draggingStudent || selectedStudent }]"
                @dragover.prevent
                @drop.prevent="dropStudent(group, $event)"
              >
                <header>
                  <strong>{{ group.name }}</strong
                  ><span>{{ group.members.length }} 人</span>
                </header>
                <small v-if="groupLocked(group)" class="dispatch-lock"
                  >派工后已有本站巡检记录 · 人员锁定</small
                >
                <small
                  v-else-if="group.mode === 'offline' && group.has_dispatch"
                  class="dispatch-lock editable-dispatch"
                  >{{
                    editable ? '已派站、未开工 · 可调整组员' : '已派站、未开工 · 组员未锁定'
                  }}</small
                >
                <p
                  v-if="group.mode === 'offline'"
                  class="driver-status"
                  :class="{ unsafe: !driverCount(group), preferred: driverCount(group) >= 2 }"
                >
                  {{
                    driverCount(group)
                      ? driverCount(group) +
                        ' 人拥有准驾证' +
                        (driverCount(group) >= 2 ? ' · 优选配置' : ' · 已满足最低要求')
                      : '缺少持准驾证人员 · 不可确认或派现场任务'
                  }}
                </p>
                <div class="member-tags">
                  <button
                    v-for="person in group.members"
                    :key="person.id"
                    type="button"
                    :draggable="editable && !loading && !saving && !personLocked(person)"
                    :disabled="!editable || loading || saving || personLocked(person)"
                    :aria-label="person.display_name + '，点击或拖动调整分组'"
                    :class="{
                      leader: person.id === group.leader_id,
                      selected: selectedStudent === person.id,
                    }"
                    :aria-pressed="selectedStudent === person.id"
                    @dragstart="startStudentDrag($event, person)"
                    @dragend="draggingStudent = null"
                    @click="selectedStudent = selectedStudent === person.id ? null : person.id"
                  >
                    {{ person.display_name }}<small v-if="person.id === group.leader_id">带队</small
                    ><small v-if="person.has_driving_permit" class="permit-tag">准驾</small
                    ><small v-if="personLocked(person)">实绩锁定</small>
                  </button>
                </div>
                <button
                  v-if="selectedStudent && canMoveTo(group)"
                  type="button"
                  class="move-here"
                  :disabled="saving || groupLocked(group)"
                  @click="dropStudent(group)"
                >
                  移至{{ group.name }}
                </button>
              </article>
            </div>
            <section v-if="editable && selectedPerson && !personLocked(selectedPerson)" class="member-availability">
              <div><strong>{{ selectedPerson.display_name }} · {{ activeDay }}</strong><p>也可直接将此人设为没空，所选日期的分组与任务会同步调整。</p></div>
              <form @submit.prevent="markSelectedBusy">
                <label>原因（选填）<input v-model.trim="busyReason" maxlength="4" :disabled="saving || loading" placeholder="最多4字" /></label>
                <button type="submit" :disabled="saving || loading">{{ saving ? '保存中…' : '设为没空' }}</button>
              </form>
              <p v-if="preview" class="draft-warning">本次操作将放弃此日期尚未采用的草案，按当前生效安排处理；其他日期草案保留。</p>
            </section>
            <div v-if="editable && videoManagers.length" class="restore-leaders">
              <span>可设为外勤带队：</span>
              <button
                v-for="person in videoManagers"
                :key="person.id"
                type="button"
                :disabled="loading || saving || personLocked(person)"
                @click="restoreLeader(person)"
              >
                {{ person.display_name }} · 设为外勤带队
              </button>
            </div>
            <p v-if="editable && displayGroups.length" class="method move-help" role="status">
              {{
                saving
                  ? '正在采用方案…'
                  : '拖动姓名可调整草案，手机或键盘可先点姓名，再点目标组“移至”。带队人离开外勤时，原组成员转入内勤。分组草案须采用后才生效；“设为没空”为独立保存操作。'
              }}
              <button v-if="selectedStudent" type="button" @click="selectedStudent = null">
                取消选择
              </button>
            </p>
            <p v-else-if="!displayGroups.length" class="empty">
              {{
                editable
                  ? '完成所选各日带队人员分工后，点击“智能生成巡检方案”。'
                  : '所选日期暂未保存巡检分组。'
              }}
            </p>
            <p
              v-if="
                preview?.source === 'generated' && !displayGroups.some((g) => g.mode === 'offline')
              "
              class="warning"
            >
              本次未安排现场带队，所有人员均安排视频巡检。
            </p>
            <p v-if="unsafeGroups.length" class="error" role="alert">
              {{
                unsafeGroups.map((g) => g.name).join('、')
              }}尚无持准驾证成员。请调整预览；已保存分组请先维护人员准驾证资料或调整成员，不能派现场任务。
            </p>
            </div>
          </section>
          <details v-if="context.excluded.length" class="excluded">
            <summary>未参与安排的人员（{{ context.excluded.length }}）</summary>
            <span v-for="person in context.excluded" :key="person.name"
              >{{ person.name }} · {{ person.reason }}</span
            >
          </details>
        </template>
      </div>
      <footer>
        <span>{{
          preview
            ? '草案未采用 · 当前安排不会自动变化'
            : '当前展示为已保存安排，可生成新方案或直接调整'
        }}</span>
        <button v-if="preview" type="button" :disabled="saving || loading" @click="discardDraft">
          放弃草案
        </button>
        <button type="button" :disabled="saving" @click="close">关闭</button>
        <div v-if="editable" class="plan-actions">
          <button v-if="rotation && context.working" type="button" class="generate-plan"
            :disabled="!batchReady || loading || saving" @click="createPreview">
            智能生成巡检方案<span>（{{ selectedDates.length }}天）</span>
          </button>
          <button type="button" class="primary" :disabled="!batchAdoptable || loading || saving" @click="confirm">
            {{ saving ? '整批采用中…' : '采用已调整方案' }}<span v-if="!saving">（{{ batchDraftCount }}天）</span>
          </button>
        </div>
      </footer>
    </dialog>
  </Teleport>
</template>
<script setup>
import axios from 'axios'
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { fieldDriverCount, currentTeamDraft, movePreviewMember, canLeadFieldTeam, isFieldLeader } from '@/utils/dailyTeamPreview'
import TransientNotice from '@/components/TransientNotice.vue'
import PlanningDateSelection from '@/components/PlanningDateSelection.vue'
import { dateSelection, preferredPlanningDay, planSession, personnelApplyPlan } from '@/utils/datedPlans'
const props = defineProps({ canEdit: { type: Boolean, default: false } })
const emit = defineEmits(['saved', 'opened', 'closed'])
const dialog = ref(null),
  context = ref(null),
  preview = ref(null),
  managerModes = ref({}),
  loading = ref(false),
  saving = ref(false),
  error = ref(''),
  success = ref('')
const dateOptions = ref([]), selectedDates = ref([]), activeDay = ref(''), sessions = ref({})
const sessionFor = day => planSession(day, activeDay.value, { context: context.value, preview: preview.value, managerModes: managerModes.value }, sessions.value)
const dayReady = session => session?.context?.working && session.context.unconfirmed?.length === 0 && session.context.people.length > 0 &&
  session.context.people.filter(canLeadFieldTeam).every(p => session.managerModes[p.id])
const batchReady = computed(() => selectedDates.value.length > 0 && selectedDates.value.every(day => dayReady(sessionFor(day))))
const batchDraftCount = computed(() => selectedDates.value.filter(day => sessionFor(day)?.preview).length)
const batchAdoptable = computed(() => batchDraftCount.value > 0 && selectedDates.value.every(day => {
  const session = sessionFor(day)
  return !session?.preview || (session.context.working && session.preview.groups.every(group => group.mode !== 'offline' ||
    fieldDriverCount(group, session.context.people) > 0))
}))
const editable = computed(() => props.canEdit && context.value?.can_edit)
const warningToast = ref(''),
  warningSequence = ref(0)
function warn(message) {
  warningToast.value = message
  warningSequence.value++
}
const lockGroups = computed(() => preview.value?.groups || context.value?.groups || [])
const personLocked = (p) =>
  lockGroups.value.some((g) => g.members.some((m) => m.id === p.id && m.dispatch_locked))
const fieldDispatched = p => lockGroups.value.some(g => g.mode === 'offline' && g.members.some(m => m.id === p.id && m.field_dispatched))
const groupLocked = (g) =>
  g.mode === 'offline' &&
  lockGroups.value.some(
    (saved) => saved.mode === 'offline' && saved.leader_id === g.leader_id && saved.dispatch_locked,
  )
const managers = computed(() =>
  (context.value?.people || []).filter(canLeadFieldTeam),
)
const managersAssigned = computed(() => managers.value.filter(p => managerModes.value[p.id]).length)
const students = computed(() =>
  (context.value?.people || []).filter((p) => p.position === '大学生'),
)
const rotation = computed(() => preview.value?.rotation || context.value?.rotation)
const rotationSortColumns = [{ key: 'offline', label: '外勤' }, { key: 'online', label: '内勤' }]
const rotationSort = ref({ key: '', direction: 'ascending' })
const rotationTableWrap = ref(null)
const nextRotationDirection = (key) => rotationSort.value.key === key && rotationSort.value.direction === 'ascending'
  ? 'descending' : 'ascending'
const displayedRotationRows = computed(() => {
  const rows = rotation.value?.people || []
  const { key, direction } = rotationSort.value
  if (!key) return rows
  const sign = direction === 'ascending' ? 1 : -1
  return rows.slice().sort((a, b) => sign * (a[key] - b[key]))
})
function sortRotationRows(key) {
  rotationSort.value = { key, direction: nextRotationDirection(key) }
  if (rotationTableWrap.value) rotationTableWrap.value.scrollTop = 0
}
const rotationById = computed(() => Object.fromEntries((rotation.value?.people || []).map(row => [row.id, row])))
const modeName = (mode) => mode === 'offline' ? '外勤' : '内勤'
const rotationPreference = (row) => row.preferred ? '优先' + modeName(row.preferred) :
  row.offline || row.online ? '天数持平' : '暂无实绩'
const rotationBasis = (row) => ({
  manager: '督导组管理人员确认',
  student_leader: '带队资格 · 手动分工',
  preserved: '保留原安排',
  fixed: '受已有安排或实绩约束',
  ranked: !row.proposed ? '按实绩排序' : !row.preferred ? '同分按准驾及预览顺序' :
    row.preferred === row.proposed ? '符合轮换倾向' : '受分工比例或准驾约束',
})[row.basis]
const rotationSummary = computed(() => {
  const ranked = rotation.value?.people.filter(row => row.basis === 'ranked') || []
  const withPreference = ranked.filter(row => row.preferred)
  if (!ranked.length) return '没有可自动轮换的人员，本次按人工分工及已有安排生成。'
  if (!withPreference.length) return `${ranked.length} 人参与自动分组，历史天数持平或暂无实绩，按准驾和分工比例安排。`
  const matched = withPreference.filter(row => row.preferred === row.proposed).length
  return `${ranked.length} 人参与自动分组，其中 ${withPreference.length} 人有轮换倾向，${matched} 人排到建议分工。`
})
const planHeading = ref(null)
function showPlan() {
  planHeading.value?.scrollIntoView({ block: 'start' })
  planHeading.value?.focus({ preventScroll: true })
}
const displayGroups = computed(() => {
  const groups = preview.value?.groups || context.value?.groups || []
  return editable.value &&
    (groups.length || unassignedPeople.value.length) &&
    !groups.some((g) => g.mode === 'online')
    ? [...groups, { name: '内勤视频组', mode: 'online', leader_id: null, members: [] }]
    : groups
})
const unassignedPeople = computed(
  () => preview.value?.unassigned_people || context.value?.unassigned_people || [],
)
const videoManagers = computed(() =>
  [
    ...displayGroups.value.filter((g) => g.mode === 'online').flatMap((g) => g.members),
    ...unassignedPeople.value,
    ...displayGroups.value.filter((g) => g.mode === 'offline').flatMap(g => g.members)
      .filter(p => p.id === selectedStudent.value && !isFieldLeader(p)),
  ].filter((p) => managers.value.some(leader => leader.id === p.id)),
)
const driverCount = (group) => fieldDriverCount(group, context.value?.people)
const unsafeGroups = computed(() =>
  displayGroups.value.filter((group) => group.mode === 'offline' && !driverCount(group)),
)
const draggingStudent = ref(null),
  selectedStudent = ref(null)
const busyReason = ref('')
const selectedPerson = computed(() => [...displayGroups.value.flatMap(g => g.members), ...unassignedPeople.value]
  .find(p => p.id === selectedStudent.value))
watch(selectedStudent, () => { busyReason.value = '' })
function startStudentDrag(event, person) {
  if (!editable.value || loading.value || saving.value || personLocked(person)) {
    event.preventDefault()
    return
  }
  draggingStudent.value = person.id
  event.dataTransfer.effectAllowed = 'move'
  event.dataTransfer.setData('application/x-inspection-student', String(person.id))
  event.dataTransfer.setData('text/plain', person.display_name)
}
async function dropStudent(group, event) {
  const studentId =
    draggingStudent.value ||
    Number(event?.dataTransfer?.getData('application/x-inspection-student')) ||
    selectedStudent.value
  if (
    !Number.isInteger(studentId) ||
    studentId < 1 ||
    !editable.value ||
    loading.value ||
    saving.value
  )
    return
  const source = displayGroups.value.find((g) => g.members.some((p) => p.id === studentId))
  const person =
    source?.members.find((p) => p.id === studentId) ||
    unassignedPeople.value.find((p) => p.id === studentId)
  if (!person) return
  if (personLocked(person) || groupLocked(group)) {
    warn(
      person.lock_reason ||
        group.lock_reason ||
        '相关外勤组或视频人员已有派工后的任务实绩，暂不能调整。',
    )
    draggingStudent.value = selectedStudent.value = null
    return
  }
  if (source?.name === group.name) {
    draggingStudent.value = selectedStudent.value = null
    return
  }
  try {
    preview.value = movePreviewMember(
      preview.value || currentTeamDraft(context.value),
      context.value.people,
      studentId,
      group.leader_id,
    )
    success.value = ''
    error.value = ''
  } catch (err) {
    warn(err.message)
  } finally {
    draggingStudent.value = selectedStudent.value = null
  }
}
function canMoveTo(group) {
  const person = [...displayGroups.value.flatMap((g) => g.members), ...unassignedPeople.value].find(
    (p) => p.id === selectedStudent.value,
  )
  return (!isFieldLeader(person) && person?.position !== '管理人员') || group.mode === 'online' || group.leader_id === person.id
}
function restoreLeader(person) {
  selectedStudent.value = person.id
  dropStudent({ mode: 'offline', leader_id: person.id, name: `外勤${person.display_name}组` })
}
function discardDraft() {
  invalidate()
  success.value = ''
  load()
}
let controller,
  serial = 0,
  disposed = false
function lockedMode(person) {
  const modes = [
    ...new Set([
      ...(person.execution_modes || (person.actual_modes || []).map((m) => m.mode)),
    ]),
  ]
  return modes.length === 1 ? modes[0] : ''
}
function invalidate() {
  preview.value = null
  draggingStudent.value = selectedStudent.value = null
  error.value = ''
  success.value = ''
}
function saveActive() {
  if (activeDay.value && context.value) sessions.value[activeDay.value] = sessionFor(activeDay.value)
}
function initialSession(data) {
  const members = data.groups.flatMap(group => group.members)
  return { context: data, preview: null, managerModes: Object.fromEntries(data.people.filter(canLeadFieldTeam)
    .map(p => {
      const saved = members.find(member => member.id === p.id)
      const mode = p.position === '大学生' && saved?.mode === 'offline' && !isFieldLeader(saved)
        ? 'auto' : lockedMode(p) || saved?.mode || 'offline'
      return [p.id, mode]
    })) }
}
function activateDay(date, persist = true) {
  if (persist) saveActive()
  activeDay.value = date
  const session = sessions.value[date]
  context.value = session?.context || null
  preview.value = session?.preview || null
  managerModes.value = session?.managerModes || {}
  selectedStudent.value = draggingStudent.value = null
}
async function selectDates(values) {
  saveActive()
  selectedDates.value = dateSelection(values, dateOptions.value)
  const next = selectedDates.value.includes(activeDay.value) ? activeDay.value : selectedDates.value[0] || ''
  const missing = selectedDates.value.filter(day => !sessions.value[day])
  activateDay(next, false)
  const ticket = ++serial
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  try {
    if (missing.length) {
      const { data } = await axios.get('/api/staff-availability/today-inspection', {
        params: { dates: JSON.stringify(missing) }, signal: controller.signal, timeout: 30000,
      })
      if (disposed || ticket !== serial) return
      for (const result of data.results) sessions.value[result.day] = initialSession(result)
    }
    activateDay(next, false)
    error.value = ''
  } catch (err) {
    if (!disposed && ticket === serial && err.code !== 'ERR_CANCELED') error.value = err.response?.data?.error || '所选日期档期读取失败，请重新选择。'
  } finally { if (ticket === serial) loading.value = false }
}
async function open() {
  warningToast.value = ''; success.value = ''; error.value = ''
  rotationSort.value = { key: '', direction: 'ascending' }
  selectedStudent.value = draggingStudent.value = null
  context.value = preview.value = null
  sessions.value = {}; selectedDates.value = []; activeDay.value = ''; dateOptions.value = []
  dialog.value.showModal(); emit('opened')
  const ticket = ++serial
  controller?.abort(); controller = new AbortController(); loading.value = true
  try {
    const { data } = await axios.get('/api/staff-availability/inspection-dates', { signal: controller.signal, timeout: 15000 })
    if (disposed || ticket !== serial) return
    dateOptions.value = data.dates
    const first = preferredPlanningDay(data.dates)
    await selectDates(first ? [first] : [])
  } catch (err) {
    if (!disposed && ticket === serial && err.code !== 'ERR_CANCELED') error.value = err.response?.data?.error || '可安排日期读取失败，请重新打开。'
  } finally { if (ticket === serial) loading.value = false }
}
async function load() {
  if (!activeDay.value) return
  delete sessions.value[activeDay.value]
  context.value = preview.value = null
  await selectDates(selectedDates.value)
}
async function createPreview() {
  if (!editable.value || !batchReady.value || loading.value || saving.value) return
  saveActive()
  const ticket = ++serial
  controller?.abort(); controller = new AbortController(); loading.value = true
  error.value = ''; success.value = ''
  try {
    const { data } = await axios.post('/api/staff-availability/today-inspection', {
      action: 'preview', plans: selectedDates.value.map(day => {
        const session = sessions.value[day]
        return { day, revision: session.context.revision, manager_modes: session.managerModes }
      }),
    }, { signal: controller.signal, timeout: 90000 })
    if (disposed || ticket !== serial) return
    for (const result of data.results) {
      const session = sessions.value[result.day]
      session.context.people = result.people; session.context.excluded = result.excluded; session.preview = result
    }
    activateDay(activeDay.value, false)
  } catch (err) {
    if (!disposed && ticket === serial && err.code !== 'ERR_CANCELED') error.value = err.response?.data?.error || '批量方案生成失败，未保存任何安排。'
  } finally { if (ticket === serial) loading.value = false }
}
async function submit() {
  if (!editable.value || saving.value || loading.value || !batchAdoptable.value) return
  saveActive()
  const plans = selectedDates.value.map(day => personnelApplyPlan(sessions.value[day])).filter(Boolean)
  saving.value = true; error.value = ''
  try {
    const { data } = await axios.post('/api/staff-availability/today-inspection', { action: 'apply', plans }, { timeout: 120000 })
    if (disposed) return
    for (const result of data.results) sessions.value[result.day] = initialSession(result)
    activateDay(activeDay.value, false)
    success.value = '已采用 ' + data.results.length + ' 天巡检安排，各日分组、站点任务和调度待选区已同步。'
    emit('saved', { ...context.value, results: data.results })
    window.dispatchEvent(new Event('inspection-schedule-changed'))
    window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
  } catch (err) {
    if (!disposed) warn(err.response?.data?.error || '批量保存未能确认，请重新读取后核对；不会部分采用。')
  } finally { saving.value = false }
}
function confirm() { submit() }
function close() {
  if (saving.value) return
  serial++
  controller?.abort()
  loading.value = false
  dialog.value?.close()
  emit('closed')
}
function backdrop(event) {
  if (event.target !== dialog.value) return
  const r = dialog.value.getBoundingClientRect()
  if (
    event.clientX < r.left ||
    event.clientX > r.right ||
    event.clientY < r.top ||
    event.clientY > r.bottom
  )
    close()
}
async function markSelectedBusy() {
  const person = selectedPerson.value
  if (!person || !editable.value || personLocked(person) || saving.value || loading.value) return
  const saved = context.value.people.find(p => p.id === person.id)
  if (!saved) return
  saving.value = true
  try {
    await axios.put('/api/staff-availability', {
      available: false, reason: busyReason.value,
      cells: [{ person_name: saved.display_name, day: activeDay.value, revision: saved.revision }],
    }, { timeout: 30000 })
    if (disposed) return
    await load()
    success.value = `${person.display_name}已设为没空，所选日期的分组、排班与待办已同步。`
    emit('saved', { ...context.value, adjusted: true })
    window.dispatchEvent(new Event('inspection-schedule-changed'))
    window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
  } catch (err) {
    if (!disposed) {
      warn(err.response?.data?.error || '没空设置未能确认，请核对最新安排后重试。')
      await load()
    }
  } finally { saving.value = false }
}
onBeforeUnmount(() => {
  disposed = true
  serial++
  controller?.abort()
  dialog.value?.close()
})
</script>
<style scoped>
.planning-help { margin:0 0 16px; padding:10px 12px; border:1px solid #cadbe5; border-radius:8px; background:#f7fafc; }
.planning-help summary { cursor:pointer; font-weight:600; font-size:13px; color:#375f77; }
.planning-day-tabs { display:flex; flex-wrap:wrap; gap:8px; margin-bottom:18px; }
.planning-day-tabs button { display:grid; gap:5px; padding:10px 14px; border:1px solid #b8ccd9; border-radius:10px; background:#f6f9fc; color:#365b75; cursor:pointer; }
.planning-day-tabs button.active { color:white; background:#206b83; border-color:#206b83; }
.planning-day-tabs small { font-size:11px; opacity:.85; }
.dispatch-lock {
  display: block;
  margin: -4px 0 12px;
  color: #7e4b18;
  font-weight: 700;
  font-size: 11px;
}
.permit-tag {
  display: inline-block;
  font-size: 11px;
  font-style: normal;
  color: #17634b;
  background: #e5f5ed;
  border-radius: 4px;
  padding: 2px 5px;
}
.driver-status {
  margin: 0 0 12px;
  padding: 7px 9px;
  background: #fff3df;
  color: #805019;
  border-radius: 6px;
  font-size: 12px;
}
.driver-status.preferred {
  background: #e5f5ed;
  color: #17634b;
}
.driver-status.unsafe {
  background: #fff0ed;
  color: #9c352a;
}
.primary {
  background: #1e6786;
  color: #fff;
  border-color: #1e6786;
}
button:where(:not(.staff-head-button)) {
  font: inherit;
  font-size: 12px;
  border: 1px solid #cbd9e7;
  border-radius: 8px;
  padding: 10px 14px;
  color: #365775;
  background: #fff;
  cursor: pointer;
}
button:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}
button:where(:not(.staff-head-button)):focus-visible,
select:focus-visible {
  outline: 2px solid #368db4;
  outline-offset: 2px;
}
.team-dialog {
  width: min(1000px, calc(100vw - 24px));
  max-height: calc(100dvh - 28px);
  padding: 0;
  margin: auto;
  border: 1px solid #cbd9e7;
  border-radius: 18px;
  box-shadow: 0 24px 80px #0d263b55;
  color: #1c3b55;
}
.team-dialog[open] {
  display: flex;
  flex-direction: column;
}
.team-dialog::backdrop {
  background: #102b4866;
  backdrop-filter: blur(4px);
}
.team-dialog > header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  padding: 22px;
  background: #163c58;
  color: #fff;
  border-bottom: 3px solid #e7ae42;
  flex-shrink: 0;
}
header small {
  color: #acd0df;
  font-size: 10px;
  letter-spacing: 1px;
}
h3 {
  font-size: 22px;
  margin: 8px 0 0;
}
h3 span {
  font-size: 13px;
  color: #bcd7e4;
  margin-left: 8px;
}
header > button {
  background: #ffffff12;
  color: #d7e9f1;
  border-color: #ffffff33;
}
.team-body {
  padding: 22px;
  overflow-y: auto;
  min-height: 0;
}
.method {
  font-size: 12px;
  line-height: 1.85;
  color: #617b92;
  margin: 0 0 16px;
}
.planning-stage {
  margin: 0 0 14px;
  min-width: 0;
  border: 1px solid #d3e2eb;
  border-radius: 13px;
  background: #fff;
}
.step-heading {
  display: flex;
  gap: 10px;
  align-items: center;
  padding: 13px 15px;
  margin: 0;
}
summary.step-heading { cursor: pointer; list-style: none; }
summary.step-heading::-webkit-details-marker,
.rotation-details summary::-webkit-details-marker { display: none; }
.step-heading > b {
  width: 32px;
  height: 32px;
  flex: 0 0 auto;
  display: grid;
  place-items: center;
  border-radius: 8px;
  background: #e3eef5;
  color: #25637f;
  font-size: 12px;
}
.step-copy { flex: 1; min-width: 0; }
.step-heading strong, .step-heading h4 {
  font-size: 15px;
  line-height: 1.35;
  margin: 0;
}
.step-heading small {
  display: block;
  font-size: 12px;
  color: #567083;
  margin-top: 4px;
}
.stage-status {
  flex: 0 0 auto;
  padding: 4px 8px;
  border-radius: 6px;
  color: #455d73;
  background: #ecf2f7;
  font-size: 12px;
  font-weight: 650;
}
.stage-status.ready { color: #176456; background: #e0f2ea; }
.stage-chevron {
  flex: 0 0 7px;
  height: 7px;
  border-right: 1.5px solid #55778b;
  border-bottom: 1.5px solid #55778b;
  transform: rotate(45deg);
  margin-right: 2px;
  margin-top: -3px;
}
details[open] > summary > .stage-chevron { transform: rotate(225deg); margin-top: 3px; }
.manager-rows, .plan-content { padding: 0 15px 14px; }
.manager-row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  align-items: center;
  padding: 12px;
  border: 1px solid #dce6ef;
  border-radius: 8px;
  margin-bottom: 8px;
}
.manager-row strong {
  font-size: 13px;
}
.manager-row small {
  display: block;
  font-size: 10px;
  color: #987237;
  margin-top: 4px;
}
select {
  font: inherit;
  font-size: 12px;
  background: #fff;
  border: 1px solid #c4d4e3;
  color: #365775;
  border-radius: 7px;
  padding: 8px;
  max-width: 55%;
}
.manager-note { margin: 10px 0 0; color: #4f6979; font-size: 12px; line-height: 1.6; }
.manager-row .rotation-hint { color: #24756d; font-size: 12px; }
.rotation-panel {
  border-color: #b4d5db;
  background: linear-gradient(148deg, #eef8f7, #fff 64%);
  color: #254854;
}
.rotation-panel .step-heading > b { background: #236d74; color: #fff; }
.rotation-content { padding: 0 15px 14px; font-size: 13px; line-height: 1.6; }
.rotation-sources {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 9px;
}
.rotation-sources article {
  border: 1px solid #cbe3df;
  border-left: 3px solid #32917f;
  border-radius: 8px;
  padding: 9px 11px;
  background: #f5fbf9;
}
.rotation-sources .video-source { border-color: #d3e2f0; border-left-color: #557eac; background: #f5f9ff; }
.rotation-sources p { margin: 3px 0 0; color: #486575; font-size: 12px; }
.rotation-rule { margin: 10px 0; color: #476373; }
.rotation-rule b { color: #234d59; margin-right: 5px; }
.rotation-toolbar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; justify-content: space-between; margin: 10px 0; }
.rotation-toolbar p { margin: 0; flex: 1 1 230px; }
.rotation-details { border: 1px solid #d3e6e9; border-radius: 8px; background: #fff; }
.rotation-details summary { display: flex; align-items: center; gap: 9px; padding: 9px 11px; list-style: none; cursor: pointer; }
.rotation-details summary strong { flex: 1; }
.rotation-details summary span:not(.stage-chevron) { font-size: 12px; color: #4f6777; }
.rotation-caption { margin: 0 0 8px; padding: 0 11px; color: #596c79; }
.rotation-table-wrap { overflow: auto; max-height: 310px; border-top: 1px solid #d3e6e9; }
.rotation-table { border-collapse: separate; border-spacing: 0; width: 100%; text-align: left; font-variant-numeric: tabular-nums; }
.rotation-table th, .rotation-table td { padding: 7px 9px; border-bottom: 1px solid #e5edf1; vertical-align: top; }
.rotation-table thead { position: sticky; top: 0; background: #eaf4f5; }
.rotation-table tbody tr:nth-child(even) { background: #f7fafc; }
.rotation-table th:first-child { white-space: nowrap; }
.rotation-sort-button {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin: -2px -3px;
  padding: 2px 3px;
  border: 0;
  border-radius: 4px;
  background: transparent;
  color: inherit;
  font: inherit;
  white-space: nowrap;
}
.rotation-sort-button span { opacity: 0; color: #256874; }
.rotation-sort-button:hover, .rotation-sort-button:focus-visible,
.rotation-table th[aria-sort] .rotation-sort-button { background: #d8ecee; }
.rotation-sort-button:hover span, .rotation-sort-button:focus-visible span,
.rotation-table th[aria-sort] .rotation-sort-button span { opacity: 1; }
@media (hover: none), (pointer: coarse) {
  .rotation-sort-button { min-height: 26px; }
  .rotation-sort-button span { opacity: 1; }
}
.rotation-table small { display: block; color: #526e7b; line-height: 1.35; }
.rotation-table .dispatch-count { color: #176456; }
.rotation-preference { display: inline-block; border-radius: 5px; padding: 1px 5px; color: #566b7c; background: #eff3f7; }
.rotation-preference.offline { color: #176456; background: #e1f2e9; }
.rotation-preference.online { color: #2e5380; background: #e7f0fa; }
#daily-team-plan { scroll-margin-top: 15px; }
.team-groups {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.unassigned-personnel {
  margin: 0 0 16px;
  padding: 15px;
  border: 1px dashed #92b9c9;
  border-left: 4px solid #2d7c8a;
  border-radius: 10px;
  background: #f0f8fa;
}
.unassigned-personnel strong {
  color: #215668;
  font-size: 14px;
}
.unassigned-personnel strong span {
  margin-left: 8px;
  font-size: 12px;
  font-weight: 500;
}
.unassigned-personnel p {
  margin: 7px 0 13px;
  color: #56798a;
  font-size: 12px;
  line-height: 1.7;
}
.dispatch-lock.editable-dispatch {
  color: #226f5b;
  background: #e8f4ec;
  border-color: #a7cfc0;
}
.team-groups article {
  border: 1px solid #e6c98c;
  border-top: 3px solid #d39d3b;
  border-radius: 10px;
  background: #fff7e4;
  padding: 14px;
}
.team-groups article.online {
  border-color: #a6c4ec;
  background: #edf4ff;
  border-top-color: #3175d1;
}
.team-groups article header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  color: #895013;
  margin-bottom: 12px;
}
.team-groups article.online header {
  color: #2056a3;
}
.team-groups article strong {
  font-size: 14px;
}
.team-groups article header span {
  font-size: 11px;
}
.member-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
}
.member-tags > button {
  border: 1px solid #d7dfe8;
  border-radius: 5px;
  background: #fff;
  padding: 5px 8px;
  font-size: 11px;
  color: #465f75;
}
.member-tags .leader {
  border-color: #d6af5d;
  color: #895013;
  font-weight: 750;
}
.member-tags > button.selected {
  outline: 2px solid #2375a7;
  outline-offset: 2px;
  box-shadow: 0 0 0 4px #d8edf6;
}
.member-tags > button:not(:disabled) {
  cursor: grab;
  border: 1px solid #bdd4e8;
}
.member-tags > button:disabled {
  opacity: 1;
  cursor: default;
}
.drop-active {
  outline: 2px dashed #8bb4d0;
  outline-offset: -4px;
}
.move-here {
  margin-top: 12px;
  background: #e5f1ff;
  color: #205c91;
}
.move-help {
  margin-top: 12px;
}
.applied-notice {
  padding: 12px 16px;
  border: 1px solid #a8cdbb;
  border-left: 4px solid #278364;
  border-radius: 8px;
  background: #edf8f1;
  color: #17583f;
  font-size: 13px;
}
.restore-leaders {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 14px;
  padding: 12px;
  border: 1px dashed #9ebcd6;
  border-radius: 8px;
  font-size: 12px;
}
.member-tags small {
  margin-left: 5px;
  font-size: 9px;
  color: #aa741b;
}
.excluded {
  margin-top: 16px;
  font-size: 11px;
  color: #7b8fa2;
}
.excluded summary {
  cursor: pointer;
}
.excluded span {
  display: inline-block;
  margin: 10px 12px 0 0;
}
.empty {
  color: #7b8fa2;
  padding: 20px 0;
  font-size: 12px;
}
.warning,
.error {
  padding: 10px 12px;
  border-radius: 7px;
  font-size: 12px;
  line-height: 1.8;
}
.warning {
  background: #fff3d9;
  color: #976529;
}
.error {
  background: #ffedf0;
  color: #b23442;
}
footer {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 16px 22px;
  border-top: 1px solid #dce5ee;
  flex-shrink: 0;
  background: #f7faff;
}
.plan-actions { display: flex; gap: 8px; margin-left: auto; }
.plan-actions button { font-weight: 650; }
.plan-actions .generate-plan { color: #155c78; border-color: #79b3c6; background: #edf8fc; }
.plan-actions .generate-plan:hover:not(:disabled) { background: #daeff7; }
.plan-actions .primary:hover:not(:disabled) { background: #154e68; }
.plan-actions span { white-space: nowrap; }
footer > span {
  flex: 1;
  align-self: center;
  min-width: 180px;
  color: #526d84;
  font-size: 12px;
  line-height: 1.6;
}
.member-availability { margin:16px 0; padding:15px; border:1px solid #e5c4c8; border-radius:12px; background:#fff7f6; color:#713542; }
.member-availability p { margin:6px 0; font-size:13px; line-height:1.6; }
.member-availability form { display:flex; flex-wrap:wrap; align-items:end; gap:12px; margin-top:12px; }
.member-availability label { display:grid; gap:6px; font-size:12px; }
.member-availability input { min-width:0; width:130px; padding:9px; border:1px solid #d9b7bd; border-radius:8px; background:#fff; font:inherit; }
.member-availability button { padding:10px 16px; border-color:#a94352; background:#a94352; color:#fff; }
.member-availability .draft-warning { margin-top:10px; color:#8a5d27; }
@media (max-width: 600px) {
  .team-dialog {
    width: calc(100vw - 16px);
    max-height: calc(100dvh - 20px);
  }
  .team-body,
  .team-dialog > header,
  footer {
    padding: 16px;
  }
  .team-groups {
    grid-template-columns: 1fr;
  }
  h3 {
    font-size: 19px;
  }
  h3 span {
    display: block;
    margin: 5px 0 0;
  }
  .manager-row {
    align-items: flex-start;
  }
  .step-heading, .manager-rows, .rotation-content, .plan-content { padding-inline: 10px; }
  .rotation-sources { grid-template-columns: 1fr; gap: 6px; }
  .rotation-table { font-size: 12px; }
  .rotation-table th, .rotation-table td { padding-inline: 4px; }
  .rotation-preference { padding-inline: 3px; }
  footer > span {
    flex-basis: 100%;
  }
  .plan-actions { width: 100%; }
  .plan-actions button { flex: 1; padding: 8px 4px; }
  .plan-actions span { display: block; }
}
</style>
