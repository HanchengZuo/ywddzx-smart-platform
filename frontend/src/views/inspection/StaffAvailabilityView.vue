<template>
  <div class="staff-page">
    <header class="staff-head surface">
      <div>
        <span class="kicker">排班系统<span class="staff-kicker-en"> / STAFF AVAILABILITY</span></span>
        <h2>人员档期</h2>
      </div>
      <div class="head-meta">
        <div class="head-actions">
          <StudentFieldLeaders v-if="board?.can_edit" />
          <DailyInspectionTeams
            v-if="board"
            :can-edit="board.can_edit"
            @opened="teamsOpened"
            @closed="teamsClosed"
            @saved="onTeamsSaved"
          />
          <span class="access">{{ board?.can_edit ? '可维护档期' : '只读查看' }}</span>
        </div>
      </div>
    </header>
    <section class="surface staff-board" :class="{ 'staff-board--compact': compact }">
      <div class="week-controls">
        <div class="week-picker">
          <button type="button" :disabled="saving" aria-label="查看上一周" @click="moveWeek(-7)">← 上一周</button>
          <label>查看日期<input v-model="week" :disabled="saving" type="date" aria-label="人员档期查看日期" /></label>
          <button type="button" :disabled="saving" aria-label="查看下一周" @click="moveWeek(7)">下一周 →</button>
          <button type="button" :disabled="saving" class="this-week" @click="week = shanghaiToday()">本周</button>
        </div>
        <div class="week-caption">
          <strong>{{ weekCaption }}</strong>
          <small>{{ board?.days.length || 0 }} 个工作日</small>
        </div>
        <div class="board-mode" role="group" aria-label="档期显示模式">
          <button type="button" :aria-pressed="!compact" @click="setCompact(false)">全量模式</button>
          <button type="button" :aria-pressed="compact" @click="setCompact(true)">极简模式</button>
        </div>
        <button v-if="board?.can_edit" class="quick-mode-button" type="button"
          :aria-pressed="quickMode" :disabled="saving" @click="quickMode = !quickMode">
          {{ quickMode ? '退出快捷设置' : '快捷设置有空 / 没空' }}
        </button>
      </div>
      <div v-if="quickMode && board?.can_edit" class="quick-mode-note" role="status">
        <div><strong>快捷设置中 · 单击切换，自动保存</strong>
          <span>有空 → 没空；没空或未确认 → 有空。仅修改今天及未来未分组、未派工的档期，其他单元格仍打开详情。</span></div>
        <label>没空原因<input v-model.trim="quickReason" maxlength="4" placeholder="选填，最多4字" :disabled="saving" /></label>
      </div>
      <div v-if="board" class="staff-stats" :aria-label="'今日档期概况 · ' + board.today">
        <div v-for="item in summaryItems" :key="item.key" :class="'stat-' + item.key">
          <span>{{ item.label }}</span
          ><strong>{{ stats[item.key] }}</strong
          ><small v-if="!compact">{{ item.hint }}</small>
        </div>
      </div>
      <div class="legend" aria-label="档期颜色说明">
        <span v-for="item in legendItems" :key="item.key" :class="'tone-' + item.key"
          ><i></i>{{ compact && item.key === 'mixed' ? '双项（现场 + 视频）' : item.label }}</span
        >
        <small v-if="compact">
          <span class="compact-mixed-key">双项＝现场 + 视频 · </span>“实”表示有实绩 · 点击单格看详情
        </small>
        <small v-else>{{
          board?.actuals_pending
            ? '今日按计划排班 · 上海时间 17:00 后展示实绩'
            : '“已排班”为计划，“实绩”为实际巡检记录'
        }}</small>
      </div>
      <details class="staff-help" :open="!compact">
        <summary>档期口径与说明</summary>
        <p>
          仅展示官方工作日（含调休上班日）。当天未设置默认有空，提前设置的没空及原因不变。上海时间
          17:00 前档期单元格按计划展示，17:00
          后自动核对实绩，现场有记录即可，视频须在巡检记录中确认完成。外勤分组如在派工后已有组员登记对应任务的巡检记录，则即时锁定成员调整，不等待17:00。原分组与派工保留，实绩和历史派工只读；不影响其他页面实时记录和任务销项。
        </p>
      </details>
      <p v-if="board && !board.calendar_known" class="warning">
        此周官方工作日日历不完整，未发布的日期不会猜测为工作日。请同步法定节假日日历后再安排。
      </p>
      <p v-if="board?.people.some((p) => !p.id)" class="warning">
        未唯一匹配启用督导组账号：{{
          board.people
            .filter((p) => !p.id)
            .map((p) => p.display_name)
            .join('、')
        }}。这些人员暂不能派工，请在用户数据管理核对姓名和账号。
      </p>
      <div v-if="error" class="error" role="alert">
        {{ error }} <button v-if="!blocked" type="button" @click="load">重试</button>
      </div>
      <p v-if="notice" class="notice" role="status">{{ notice }}</p>
      <p v-if="loading && !board" role="status" class="empty">正在读取人员档期…</p>
      <div
        v-else-if="board?.days.length"
        class="staff-grid"
        :class="compact ? 'staff-grid--compact' : 'staff-grid--full'"
        :style="compact ? { '--staff-day-count': board.days.length } : null"
        :aria-busy="loading"
      >
        <table>
          <caption class="sr-only">
            人员工作日档期。逐个单元格设置，无批量操作。
          </caption>
          <colgroup>
            <col class="name-col" />
            <col v-if="!compact" class="position-col" />
            <col v-for="day in board.days" :key="day.day" />
          </colgroup>
          <thead>
            <tr>
              <th scope="col">{{ compact ? '姓名' : '姓名 / 日期' }}</th>
              <th v-if="!compact" scope="col">岗位</th>
              <th
                v-for="day in board.days"
                :key="day.day"
                scope="col"
                :class="{ today: day.day === board.today }"
              >
                <b>{{ day.day.slice(5).replace('-', compact ? '/' : ' / ') }}</b>
                <small>{{ day.weekday }}<em v-if="day.day === board.today">今天</em></small>
              </th>
            </tr>
          </thead>
          <tbody v-for="group in staffGroups" :key="group.label">
            <tr class="staff-divider">
              <th :colspan="board.days.length + (compact ? 1 : 2)" scope="rowgroup">
                {{ group.label }}<span>{{ group.people.length }} 人</span>
              </th>
            </tr>
            <tr
              v-for="person in group.people"
              :key="person.display_name"
              class="staff-person-row data-row-guide"
              :class="{ 'is-self': isCurrentPerson(person, board.current_user_id) }"
            >
              <th scope="row" class="person-name">
                <span
                  >{{ person.display_name
                  }}<em v-if="isCurrentPerson(person, board.current_user_id)" class="self-badge"
                    >本人</em
                  ><small v-if="!person.id">待匹配账号</small></span
                >
              </th>
              <td v-if="!compact" class="position">
                <span :class="{ manager: person.position === '管理人员' }">{{
                  person.position
                }}</span>
              </td>
              <td
                v-for="day in board.days"
                :key="day.day"
                class="day-cell"
                :class="{ 'today-cell': day.day === board.today }"
              >
                <button
                  type="button"
                  class="staff-cell"
                  :class="[
                    'tone-' + state(person, day).tone,
                    { 'is-actual': state(person, day).stage === '实绩' },
                    { 'is-self': isCurrentPerson(person, board.current_user_id) },
                  ]"
                  :disabled="loading || saving || !!error"
                  :aria-label="
                    person.display_name + '，' + day.day + '，' + state(person, day).label + '，' + state(person, day).stage
                  "
                  :title="compact ? compactCellTitle(person, day) : undefined"
                  @click="handleCellClick(person, day)"
                >
                  <span v-if="quickMode && quickEligible(person, day)" class="quick-cell-mark" aria-hidden="true">↔</span>
                  <template v-if="compact">
                    <b>{{ compactLabels[state(person, day).tone] || state(person, day).label }}</b>
                    <span v-if="state(person, day).stage === '实绩'" class="actual-mark" aria-hidden="true">实</span>
                  </template>
                  <template v-else>
                    <small class="mobile-date">{{ day.day.slice(5) }} {{ day.weekday }}</small>
                    <span class="cell-stage"
                      ><i></i>{{ state(person, day).stage
                      }}<em v-if="person.cells[day.day].read_only">只读</em></span
                    >
                    <b>{{ state(person, day).label }}</b>
                    <small
                      v-if="person.cells[day.day].field_group_names?.length"
                      class="field-group-label"
                    >
                      {{ person.cells[day.day].has_actual ? '原安排：' : ''
                      }}{{ person.cells[day.day].field_group_names.join('、') }}
                    </small>
                    <small class="cell-detail">{{ state(person, day).detail || '—' }}</small>
                  </template>
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else-if="board" class="empty">此周没有已发布的工作日。</p>
      <footer v-if="!compact" class="staff-footer">
        <strong>逐格维护 · 修改留痕</strong>
        <span
          >档期与排班由所有获授权用户共享。对应任务未产生实绩时可调整分组或标记没空，系统同步所选日期的排班与个人待办；历史记录保留。</span
        >
      </footer>
    </section>
    <Teleport to="body">
      <TransientNotice v-if="!selection" class="quick-warning" :message="warningToast"
        :sequence="warningSequence" @dismiss="warningToast = ''" />
      <dialog
        ref="dialog"
        class="staff-dialog"
        aria-labelledby="staff-edit-title"
        @cancel.prevent="close"
        @click="backdrop"
        @close="selection = null"
      >
        <template v-if="selection">
          <header>
            <div>
              <small>人员档期 / {{ editable ? '设置单日安排' : '查看档期' }}</small>
              <h3 id="staff-edit-title">{{ selection.person_name }} · {{ selection.day }}</h3>
            </div>
            <button type="button" :disabled="saving" aria-label="关闭档期设置" @click="close">
              ×
            </button>
          </header>
          <TransientNotice
            :message="warningToast"
            :sequence="warningSequence"
            @dismiss="warningToast = ''"
          />
          <div class="dialog-body">
            <p v-if="detailLoading" class="edit-hint" role="status">正在核对原派工与最新实绩…</p>
            <p v-if="detailError" class="error" role="alert">
              {{ detailError }} <button type="button" @click="loadDetail">重新读取详情</button>
            </p>
            <div class="staff-dialog-layout">
              <aside class="staff-edit-pane">
                <div
                  v-if="selectionState"
                  class="current-arrangement"
                  :class="'tone-' + selectionState.tone"
                >
                  <strong>{{ selectionState.label }}</strong
                  ><span
                    >{{ selectionState.stage }} ·
                    {{ selectionState.detail || '此日没有实际巡检记录' }}</span
                  >
                </div>
                <template v-if="editable">
                  <div
                    v-if="historical"
                    class="status-picker history-picker"
                    aria-label="补录历史档期"
                  >
                    <button
                      v-for="item in historyOptions"
                      :key="item.value"
                      type="button"
                      :class="item.value"
                      :aria-pressed="historyStatus === item.value"
                      :disabled="saving"
                      @click="historyStatus = item.value"
                    >
                      <b>{{ item.label }}</b
                      ><small>{{ item.hint }}</small>
                    </button>
                  </div>
                  <div v-else class="status-picker" aria-label="选择当天档期">
                    <button
                      type="button"
                      :aria-pressed="available"
                      class="free"
                      :disabled="saving"
                      @click="available = true"
                    >
                      <b>有空</b><small>允许安排巡检</small>
                    </button>
                    <button
                      type="button"
                      :aria-pressed="!available"
                      class="busy"
                      :disabled="saving"
                      @click="available = false"
                    >
                      <b>没空</b><small>当天不参与派工</small>
                    </button>
                  </div>
                  <label v-if="historical ? historyStatus === 'busy' : !available" class="reason"
                    >原因（选填，最多4字）<input
                      v-model="reason"
                      :disabled="saving"
                      maxlength="4"
                      placeholder="如：休假、培训、出差"
                  /></label>
                  <p v-if="historical" class="edit-hint">
                    历史补录仅修改此人的档期显示，不会新增、删除或修改实际巡检记录。选择“自动记录”可恢复按原始巡检记录展示。
                  </p>
                  <p v-else class="edit-hint">
                    对应任务未发生实绩即可标记没空。普通外勤成员退出不影响原组任务；带队人退出则解散原组、撤下计划，大学生转内勤待分配。内勤人员的所选日期整站视频任务自动撤下。原安排与变更留痕，其他日期及历史未完成任务不受影响。
                  </p>
                </template>
                <p v-else-if="detail" class="edit-hint readonly-explanation">
                  {{ detail.cell.read_only_reason || '当前账号只有查看权限，不能修改档期。' }}
                </p>
                <p v-if="originalRecords" class="edit-hint">原始巡检记录：{{ originalRecords }}</p>
                <p v-if="savedMeta" class="saved-meta">{{ savedMeta }}</p>
              </aside>
              <section class="staff-evidence-pane">
                <h4>委派任务与执行进度</h4>
                <StaffDispatchDetails v-if="detail" :cell="detail.cell" :records="detail.records" />
                <p v-else class="edit-hint">核对原派工与巡检记录后显示详情。</p>
              </section>
            </div>
          </div>
          <footer>
            <button type="button" :disabled="saving" @click="close">关闭</button
            ><button
              v-if="editable"
              type="button"
              class="primary"
              :disabled="saving || conflict"
              @click="save"
            >
              {{ saving ? '保存中…' : '保存档期' }}
            </button>
          </footer>
        </template>
      </dialog>
    </Teleport>
  </div>
</template>

<script setup>
import axios from 'axios'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import {
  offsetDay,
  shanghaiToday,
  staffCellPresentation,
  staffTodaySummary,
  isCurrentPerson,
  canQuickToggleAvailability,
} from '@/utils/staffScheduling'
import { createAdaptivePolling } from '@/utils/adaptivePolling'
import { actualsRefreshDelay } from '@/utils/staffActuals'
import DailyInspectionTeams from '@/components/DailyInspectionTeams.vue'
import StudentFieldLeaders from '@/components/StudentFieldLeaders.vue'
import StaffDispatchDetails from '@/components/StaffDispatchDetails.vue'
import TransientNotice from '@/components/TransientNotice.vue'
let displayModeKey
const compact = ref(false)
try {
  displayModeKey = `staff-availability:display-mode:${localStorage.getItem('user_id') || 'anonymous'}`
  compact.value = localStorage.getItem(displayModeKey) === 'compact'
} catch {
  // The switch still works when browser storage is unavailable.
}
function setCompact(value) {
  if (value === compact.value) return
  compact.value = value
  try {
    if (displayModeKey) localStorage.setItem(displayModeKey, value ? 'compact' : 'full')
  } catch {
    // Keep the current selection for this visit.
  }
}
const compactLabels = { offline: '现场', online: '视频', mixed: '双项', past: '无记录' }
const quickMode = ref(false)
const quickReason = ref('')
const warningToast = ref(''),
  warningSequence = ref(0)
function warn(message) {
  warningToast.value = message
  warningSequence.value++
}
const week = ref(shanghaiToday()),
  board = shallowRef(null),
  loading = ref(false),
  saving = ref(false)
const error = ref(''),
  notice = ref(''),
  blocked = ref(false)
const selection = ref(null),
  selectionState = ref(null),
  available = ref(true),
  reason = ref(''),
  savedMeta = ref(''),
  editable = ref(false)
const historyStatus = ref('auto'),
  originalRecords = ref(''),
  teamsOpen = ref(false)
const historical = computed(() =>
  Boolean(
    selection.value &&
    selection.value.day < (detail.value?.today || board.value?.today || shanghaiToday()),
  ),
)
const staffGroups = computed(() =>
  ['管理人员', '大学生'].map((label) => ({
    label,
    people: (board.value?.people || []).filter((p) => p.position === label),
  })),
)
const historyOptions = [
  { value: 'offline', label: '现场巡检', hint: '人工补录' },
  { value: 'online', label: '视频巡检', hint: '人工补录' },
  { value: 'busy', label: '没空', hint: '可填写原因' },
  { value: 'auto', label: '自动记录', hint: '恢复原始巡检记录' },
]
const dialog = ref(null),
  conflict = ref(false)
const detail = ref(null),
  detailLoading = ref(false),
  detailError = ref('')
let detailController,
  detailSerial = 0
let controller,
  serial = 0,
  disposed = false,
  timer,
  actualsTimer
const summaryItems = [
  { key: 'free', label: '有空待排', hint: '今日有空未安排 · 人' },
  { key: 'busy', label: '没空', hint: '今日没空 · 人' },
  { key: 'unknown', label: '未确认', hint: '今日待确认 · 人' },
  { key: 'offline', label: '现场巡检', hint: '今日计划 / 实绩 · 人' },
  { key: 'online', label: '视频巡检', hint: '今日计划 / 实绩 · 人' },
]
const legendItems = [
  { key: 'free', label: '有空' },
  { key: 'busy', label: '没空' },
  { key: 'unknown', label: '未确认' },
  { key: 'offline', label: '现场' },
  { key: 'online', label: '视频' },
  { key: 'mixed', label: '现场 + 视频' },
]
const stats = computed(() => staffTodaySummary(board.value))
const weekCaption = computed(() => (board.value ? board.value.week + ' 起的一周' : '工作日档期'))
const cellStates = computed(() => {
  const data = board.value
  return new Map((data?.people || []).map(person => [
    person.display_name,
    Object.fromEntries(data.days.map(day => [day.day, staffCellPresentation(person.cells[day.day], day.day, data.today)])),
  ]))
})
function state(person, day) {
  return cellStates.value.get(person.display_name)[day.day]
}
function compactCellTitle(person, day) {
  const current = state(person, day)
  return [current.stage, current.label, current.detail].filter(Boolean).join(' · ')
}
function quickEligible(person, day) {
  return canQuickToggleAvailability(person.cells[day.day], day.day, board.value.today, board.value.can_edit)
}
async function handleCellClick(person, day) {
  if (saving.value || loading.value) return
  if (!quickMode.value || !quickEligible(person, day)) return openCell(person, day)
  warningToast.value = ''
  const cell = person.cells[day.day]
  const nextAvailable = cell.available !== true
  saving.value = true
  polling.pause()
  notice.value = ''
  try {
    await axios.put('/api/staff-availability', {
      cells: [{ person_name: person.display_name, day: day.day, revision: cell.revision }],
      available: nextAvailable, reason: nextAvailable ? '' : quickReason.value, quick_toggle: true,
    }, { timeout: 30000 })
    if (disposed) return
    notice.value = `${person.display_name} · ${day.day} 已设为${nextAvailable ? '有空' : '没空'}。`
    window.dispatchEvent(new Event('inspection-schedule-changed'))
    window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
    await load()
  } catch (err) {
    if (!disposed) {
      warn(err.response?.data?.error || '保存失败，未确认修改结果，请重新核对。')
      await load()
    }
  } finally {
    saving.value = false
    if (!disposed) polling.start()
  }
}
async function load() {
  if (blocked.value || disposed) return
  const ticket = ++serial
  controller?.abort()
  controller = new AbortController()
  loading.value = true
  try {
    const { data } = await axios.get('/api/staff-availability', {
      params: { week: week.value },
      signal: controller.signal,
      timeout: 15000,
    })
    if (ticket !== serial || disposed) return
    board.value = data
    armActualsRefresh(data)
    error.value = ''
  } catch (err) {
    if (ticket !== serial || disposed || err.code === 'ERR_CANCELED') return
    error.value = err.response?.data?.error || '档期读取失败，请重试。'
    if ([401, 403].includes(err.response?.status)) {
      blocked.value = true
      board.value = null
    }
  } finally {
    if (ticket === serial) loading.value = false
  }
}
function moveWeek(offset) {
  week.value = offsetDay(
    board.value?.week || (/^\d{4}-\d{2}-\d{2}$/.test(week.value) ? week.value : shanghaiToday()),
    offset,
  )
}
function armActualsRefresh(data) {
  clearTimeout(actualsTimer)
  const delay = actualsRefreshDelay(data)
  if (!disposed && !blocked.value && delay !== null)
    actualsTimer = setTimeout(refreshActuals, delay)
}
async function refreshActuals() {
  if (disposed || blocked.value || document.hidden || !navigator.onLine) return
  if (saving.value) {
    actualsTimer = setTimeout(refreshActuals, 1000)
    return
  }
  if (dialog.value?.open && selection.value) {
    const original = selection.value
    const draft = {
      revision: original.revision,
      available: available.value,
      reason: reason.value,
      history: historyStatus.value,
    }
    await loadDetail()
    // Keep an unsaved draft only if the same cell is still editable and its saved revision did not change.
    if (
      selection.value === original &&
      editable.value &&
      selection.value.revision === draft.revision
    ) {
      available.value = draft.available
      reason.value = draft.reason
      historyStatus.value = draft.history
    }
  }
  await load()
}
async function openCell(person, day) {
  const value = person.cells[day.day]
  selection.value = { person_name: person.display_name, day: day.day, revision: value.revision }
  selectionState.value = state(person, day)
  available.value = value.available !== false
  reason.value = value.reason
  historyStatus.value = value.history_status || 'auto'
  originalRecords.value = (value.actual_modes || [])
    .map((m) => (m.mode === 'offline' ? '现场' : '视频') + m.count + '张检查表')
    .join('、')
  savedMeta.value = value.updated_at
    ? person.display_name + '的档期由' + value.updated_by_name + '于' + value.updated_at + '保存'
    : '此档期尚未设置。'
  editable.value = false
  detail.value = null
  detailError.value = ''
  conflict.value = false
  polling.pause()
  await nextTick()
  if (!disposed) {
    dialog.value.showModal()
    await loadDetail()
  }
}
async function loadDetail() {
  if (!selection.value || disposed) return
  const selected = { ...selection.value },
    ticket = ++detailSerial
  detailController?.abort()
  detailController = new AbortController()
  detailLoading.value = true
  editable.value = false
  detailError.value = ''
  try {
    const { data } = await axios.get('/api/staff-availability/detail', {
      params: { person_name: selected.person_name, day: selected.day },
      signal: detailController.signal,
      timeout: 15000,
    })
    if (disposed || ticket !== detailSerial || !selection.value) return
    detail.value = data
    armActualsRefresh(data)
    const value = data.cell
    selection.value.revision = value.revision
    selectionState.value = staffCellPresentation(value, data.day, data.today)
    available.value = value.available !== false
    reason.value = value.reason
    historyStatus.value = value.history_status || 'auto'
    savedMeta.value = value.updated_at
      ? `${selected.person_name}的档期由${value.updated_by_name}于${value.updated_at}保存`
      : '此档期尚未设置。'
    originalRecords.value = ''
    editable.value = Boolean(
      data.can_edit && !value.read_only,
    )
  } catch (err) {
    if (!disposed && ticket === detailSerial && err.code !== 'ERR_CANCELED')
      detailError.value = err.response?.data?.error || '无法核对实绩，暂不能调整档期，请重试。'
  } finally {
    if (ticket === detailSerial) detailLoading.value = false
  }
}
function close() {
  if (!saving.value) {
    detailSerial++
    detailController?.abort()
    detailLoading.value = false
    detail.value = null
    dialog.value?.close()
    selection.value = null
    polling.start()
  }
}
function backdrop(event) {
  if (event.target === dialog.value) {
    const r = dialog.value.getBoundingClientRect()
    if (
      event.clientX < r.left ||
      event.clientX > r.right ||
      event.clientY < r.top ||
      event.clientY > r.bottom
    )
      close()
  }
}
async function save() {
  if (saving.value || !editable.value || conflict.value || !selection.value) return
  saving.value = true
  try {
    await axios.put(
      '/api/staff-availability',
      {
        cells: [selection.value],
        ...(historical.value
          ? { history_status: historyStatus.value }
          : { available: available.value }),
        reason: reason.value,
      },
      { timeout: 30000 },
    )
    if (disposed) return
    const wasHistorical = historical.value
    dialog.value.close()
    selection.value = null
    notice.value = wasHistorical
      ? '历史档期已保存，原始巡检记录保持不变。'
      : '档期已保存；未派站人员的分组和调度待选区已同步更新。'
    window.dispatchEvent(new Event('inspection-schedule-changed'))
    window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
    await load()
  } catch (err) {
    if (!disposed) {
      conflict.value = err.response?.status === 409
      warn(err.response?.data?.error || '保存失败，请重试。')
      if (conflict.value) {
        await loadDetail()
        await load()
        conflict.value = false
      }
    }
  } finally {
    saving.value = false
    polling.start()
  }
}
async function onTeamsSaved(data) {
  // Switching weeks destroys the board's dialog component. Defer that jump
  // until it closes so multi-date drafts can still be reviewed after adoption.
  if (!data.adjusted) teamsFocusDay = data.day
  await nextTick()
  clearTimeout(timer)
  await load()
  notice.value = `已保存 ${data.results?.length || 1} 天巡检分组，可在表格查看各日的带队安排。`
}
let teamsFocusDay = ''
function teamsOpened() {
  teamsOpen.value = true
  polling.pause()
}
function teamsClosed() {
  teamsOpen.value = false
  if (teamsFocusDay) {
    week.value = teamsFocusDay
    teamsFocusDay = ''
  }
  polling.start()
}
const polling = createAdaptivePolling({
  task: load,
  canRun: () =>
    !disposed &&
    !document.hidden &&
    navigator.onLine &&
    !saving.value &&
    !blocked.value &&
    !teamsOpen.value &&
    !dialog.value?.open,
})
function visibility() {
  if (document.hidden || !navigator.onLine) polling.pause()
  else {
    if (dialog.value?.open && detail.value?.actuals_pending) refreshActuals()
    polling.start({ immediate: true })
  }
}
watch(week, () => {
  serial++
  controller?.abort()
  clearTimeout(timer)
  board.value = null
  notice.value = ''
  timer = setTimeout(load, 180)
})
onMounted(() => {
  load()
  polling.start()
  document.addEventListener('visibilitychange', visibility)
  window.addEventListener('online', visibility)
  window.addEventListener('offline', visibility)
})
onBeforeUnmount(() => {
  detailSerial++
  detailController?.abort()
  disposed = true
  serial++
  controller?.abort()
  clearTimeout(timer)
  clearTimeout(actualsTimer)
  polling.dispose()
  dialog.value?.close()
  document.removeEventListener('visibilitychange', visibility)
  window.removeEventListener('online', visibility)
  window.removeEventListener('offline', visibility)
})
</script>

<style scoped>
.quick-mode-button { padding:9px 14px; border:1px solid #207687; border-radius:9px; background:#edf7f8; color:#175669; font:inherit; font-size:13px; font-weight:700; cursor:pointer; }
.quick-mode-button[aria-pressed="true"] { background:#195b70; color:#fff; }
.quick-mode-button:disabled { opacity:.6; cursor:wait; }
.quick-mode-note { display:flex; flex-wrap:wrap; align-items:center; justify-content:space-between; gap:10px 20px; margin:0 22px 14px; padding:12px 16px; border:1px solid #a8cdd7; border-left:4px solid #207687; border-radius:10px; background:#eef8fa; color:#24566b; font-size:13px; line-height:1.6; }
.quick-mode-note strong,.quick-mode-note span { display:block; }
.quick-mode-note label { display:flex; align-items:center; gap:8px; }
.quick-mode-note input { width:140px; min-height:34px; border:1px solid #abc6d1; border-radius:7px; padding:0 8px; background:#fff; color:#243e51; font:inherit; }
.quick-cell-mark { display:inline-block; font-size:12px; opacity:.8; }
.quick-warning { position:fixed; top:calc(var(--app-header-height, 84px) + 12px); z-index:2000; }
.cell-stage em {
  font-style: normal;
  font-size: 9px;
  padding: 1px 4px;
  border: 1px solid currentColor;
  border-radius: 4px;
  opacity: 0.75;
}
.self-badge {
  display: inline-block;
  margin-left: 6px;
  padding: 2px 5px;
  border-radius: 5px;
  color: #075e63;
  background: #c9f2eb;
  font-size: 10px;
  font-style: normal;
  white-space: nowrap;
}
.staff-person-row.is-self .person-name {
  --row-guide-rest-shadow: inset 4px 0 #12858a;
  --row-guide-marker: var(--row-guide-rest-shadow);
  background: #e8f7f4;
}
.staff-cell.is-self {
  outline: 2px solid #12858a;
  outline-offset: -3px;
}
.field-group-label {
  display: block;
  width: fit-content;
  max-width: 100%;
  padding: 3px 7px;
  border: 1px solid #d6982e;
  border-radius: 5px;
  background: #fff0c6;
  color: #764509;
  font-weight: 700;
  overflow-wrap: anywhere;
}
.staff-page {
  --staff-sticky-top: -24px;
  display: grid;
  gap: 18px;
  min-width: 0;
  color: #18344f;
  container-type: inline-size;
  overflow-anchor: none;
}
.surface {
  background: #fff;
  border: 1px solid #cbd9e7;
  border-radius: 18px;
  box-shadow: 0 8px 28px #102b4510;
}
.staff-head {
  padding: 14px 22px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  background:
    radial-gradient(ellipse at 90% 0, #296d87 0, transparent 55%),
    linear-gradient(115deg, #102e4c, #194763);
  border-color: #173f5d;
  color: #fff;
  border-bottom: 4px solid #e7ae42;
}
.kicker {
  font-size: 10px;
  letter-spacing: 2px;
  color: #9bd6e2;
  font-weight: 700;
}
h2 {
  font-size: 24px;
  margin: 4px 0 0;
  letter-spacing: 2px;
}
.head-meta {
  flex-shrink: 0;
  max-width: 100%;
}
.head-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  white-space: nowrap;
}
.head-actions :deep(.staff-head-button),
.head-actions .access {
  box-sizing: border-box;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 38px;
  padding: 8px 12px;
  border: 1px solid transparent;
  border-radius: 8px;
  font: inherit;
  font-size: 12px;
  line-height: 16px;
  white-space: nowrap;
}
.head-actions :deep(.staff-head-button) {
  color: #eff9fc;
  background: #d8f1fa19;
  border-color: #a9d2df82;
  font-weight: 700;
  cursor: pointer;
}
.head-actions :deep(.staff-head-button:hover:not(:disabled)) {
  background: #d8f1fa32;
  border-color: #c6e3ed;
}
.head-actions :deep(.staff-head-button--primary) {
  color: #173c59;
  background: #f2c35c;
  border-color: #ffda83;
}
.head-actions :deep(.staff-head-button--primary:hover:not(:disabled)) {
  background: #ffcf68;
  border-color: #ffe4a1;
}
.head-actions :deep(.staff-head-button:focus-visible) {
  outline: 2px solid #b7e3f0;
  outline-offset: 2px;
}
.head-actions :deep(.staff-head-button:disabled) {
  opacity: .6;
  cursor: wait;
}
.head-actions .access {
  color: #cee5ee;
  background: #ffffff0d;
  border-color: #ffffff24;
}
.week-controls {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px 14px;
  flex-wrap: wrap;
  padding: 12px 22px;
}
.week-picker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.week-picker label {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: #51687e;
}
.week-caption {
  display: grid;
  gap: 6px;
  text-align: right;
  font-size: 13px;
}
.week-caption small {
  font-size: 11px;
  color: #627a90;
}
.staff-stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  margin: 0 22px 18px;
  border: 1px solid #d7e2ed;
  border-radius: 10px;
}
.staff-stats > div {
  display: grid;
  grid-template-columns: 1fr auto;
  gap: 8px;
  padding: 14px 16px;
  border-top: 3px solid var(--stat-color, #64748b);
  border-right: 1px solid #dce5ee;
}
.staff-stats > div:first-child {
  border-radius: 10px 0 0 0;
}
.staff-stats > div:last-child {
  border-right: 0;
  border-radius: 0 10px 0 0;
}
.staff-stats span {
  align-self: center;
  font-size: 12px;
  color: #415c75;
}
.staff-stats strong {
  font-size: 25px;
  color: var(--stat-color);
  font-variant-numeric: tabular-nums;
}
.staff-stats small {
  grid-column: 1 / -1;
  color: #6b8196;
  font-size: 10px;
}
.stat-free {
  --stat-color: #137b54;
}
.stat-busy {
  --stat-color: #c03c43;
}
.stat-unknown {
  --stat-color: #697c92;
}
.stat-offline {
  --stat-color: #ac6314;
}
.stat-online {
  --stat-color: #2468c4;
}
.legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 18px;
  margin: 0 22px;
  padding: 12px 0;
  border-block: 1px solid #e0e7f0;
}
.legend > span {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 11px;
  color: #456078;
  background: none;
}
.legend i {
  height: 10px;
  width: 10px;
  border-radius: 3px;
  background: var(--tone);
}
.legend > small {
  margin-left: auto;
  color: #6b8196;
  font-size: 10px;
}
.tone-free {
  --tone: #16845c;
  --tone-bg: #dff2e7;
  --tone-ink: #12653f;
  --tone-line: #a4d9bd;
}
.tone-busy {
  --tone: #d14650;
  --tone-bg: #fbe4e6;
  --tone-ink: #a52c38;
  --tone-line: #edb4bb;
}
.tone-unknown {
  --tone: #8b9db1;
  --tone-bg: #eef2f7;
  --tone-ink: #566d83;
  --tone-line: #d5dfe9;
}
.tone-offline {
  --tone: #c7811a;
  --tone-bg: #ffedc9;
  --tone-ink: #895013;
  --tone-line: #e4bd70;
}
.tone-online {
  --tone: #3175d1;
  --tone-bg: #deebff;
  --tone-ink: #2056a3;
  --tone-line: #a7c7f1;
}
.tone-mixed {
  --tone: #0e8494;
  --tone-bg: #d7f0f2;
  --tone-ink: #11636c;
  --tone-line: #91cfd7;
}
.tone-past {
  --tone: #a6b4c1;
  --tone-bg: #f7f9fb;
  --tone-ink: #8394a3;
  --tone-line: #e5eaf0;
}
.staff-help {
  margin: 12px 22px;
  color: #60778d;
  font-size: 12px;
  line-height: 1.9;
}
.staff-help summary {
  width: fit-content;
  color: #365775;
  cursor: pointer;
  font-weight: 600;
}
.staff-help p {
  margin: 6px 0 0;
}
.board-mode {
  display: inline-flex;
  gap: 3px;
  padding: 3px;
  border: 1px solid #cbd9e7;
  border-radius: 9px;
  background: #eef3f8;
}
.board-mode button {
  background: transparent;
  border-color: transparent;
  padding: 7px 10px;
  font-weight: 600;
  white-space: nowrap;
}
.board-mode button[aria-pressed='true'] {
  background: #1e5575;
  color: #fff;
}
.warning,
.error,
.notice {
  margin: 12px 22px;
  padding: 10px 12px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.8;
}
.warning {
  color: #926121;
  background: #fff5df;
  border-left: 3px solid #d69c36;
}
.error {
  color: #b23442;
  background: #ffedf0;
}
.notice {
  color: #166849;
  background: #e8f5ec;
  border-left: 3px solid #2d966b;
}
.staff-grid table {
  width: 100%;
  border-spacing: 0;
  table-layout: fixed;
  font-size: 12px;
}
.name-col {
  width: 124px;
}
.position-col {
  width: 90px;
}
th,
td {
  border-bottom: 1px solid #dce5ee;
  border-right: 1px solid #dce5ee;
  text-align: center;
  padding: 0;
}
tr > :last-child {
  border-right: 0;
}
thead th {
  position: sticky;
  top: var(--staff-sticky-top);
  z-index: 2;
  height: 68px;
  background: #173c59;
  color: #fff;
  font-size: 12px;
  border-color: #31526c;
  box-shadow: 0 2px 0 #1c6680;
}
thead th b {
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  letter-spacing: 1px;
}
thead small {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  color: #b7cede;
  font-size: 10px;
  font-weight: 400;
}
thead em {
  color: #fff;
  background: #247e96;
  border-radius: 4px;
  padding: 1px 4px;
  font-size: 9px;
  font-style: normal;
}
thead .today {
  background: #155c72;
  box-shadow:
    inset 0 3px #5ac8cf,
    0 2px #1c6680;
}
.person-name {
  padding: 14px;
  text-align: left;
  font-weight: 700;
  background: #f5f8fc;
  font-size: 13px;
}
.person-name small {
  display: block;
  color: #a06b3b;
  font-weight: 400;
  font-size: 10px;
  margin-top: 5px;
}
.position {
  background: #fafcfe;
}
.position span {
  display: inline-block;
  padding: 4px 6px;
  background: #edf2f8;
  color: #63758c;
  border: 1px solid #dce5ee;
  border-radius: 5px;
  font-size: 10px;
}
.position .manager {
  color: #224f79;
  background: #e5eef8;
  border-color: #bfcee2;
}
.staff-divider th {
  text-align: left;
  padding: 12px 16px;
  font-size: 13px;
  letter-spacing: 1px;
  color: #1a5273;
  background: #dfeaf3;
  border-top: 3px solid #3c7895;
  border-bottom: 1px solid #bdd1e0;
}
.staff-divider span {
  margin-left: 10px;
  font-size: 10px;
  letter-spacing: 0;
  font-weight: 400;
  color: #557992;
}
.status-picker.history-picker {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
}
.history-picker .offline {
  color: #895013;
  background: #fff1d3;
}
.history-picker .online {
  color: #2056a3;
  background: #e6efff;
}
.history-picker .busy {
  color: #ac3340;
  background: #fce9ec;
}
.history-picker .auto {
  color: #5a7086;
  background: #eef3f8;
}
.day-cell {
  padding: 6px;
  background: #fff;
}
.today-cell {
  background: #f0f8fb;
}
.staff-cell {
  width: 100%;
  min-height: 76px;
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  justify-content: center;
  gap: 5px;
  padding: 10px 12px;
  border: 1px solid var(--tone-line);
  border-left: 4px solid var(--tone);
  border-radius: 7px;
  color: var(--tone-ink);
  background: var(--tone-bg);
  font: inherit;
  cursor: pointer;
  text-align: left;
  transition:
    box-shadow 140ms ease,
    border-color 140ms ease;
}
.staff-cell b {
  font-size: 13px;
  font-weight: 700;
  line-height: 1.4;
}
.cell-stage {
  display: flex;
  align-items: center;
  gap: 5px;
  font-size: 9px;
  opacity: 0.85;
}
.cell-stage i {
  width: 5px;
  height: 5px;
  border-radius: 50%;
  background: var(--tone);
}
.cell-detail {
  font-size: 10px;
  line-height: 1.5;
  opacity: 0.85;
  overflow-wrap: anywhere;
}
.staff-cell:hover:not(:disabled) {
  border-color: var(--tone);
  box-shadow: 0 2px 8px #14334c16;
}
.staff-cell:focus-visible {
  outline: 2px solid #206d9c;
  outline-offset: 2px;
}
.staff-cell:disabled {
  cursor: wait;
  opacity: 0.65;
}
.staff-cell.is-actual {
  border-top: 2px solid var(--tone);
}
.mobile-date {
  display: none;
}
.staff-footer {
  padding: 16px 22px;
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
  font-size: 11px;
  line-height: 1.8;
  color: #697e92;
}
.staff-footer strong {
  color: #315a79;
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  clip-path: inset(50%);
}
.empty {
  text-align: center;
  padding: 50px 20px;
  color: #6d8398;
  font-size: 13px;
}
.staff-dialog {
  width: min(1120px, calc(100vw - 24px));
  max-width: none;
  max-height: calc(100dvh - 24px);
  padding: 0;
  margin: auto;
  border: 1px solid #cbd8e5;
  border-radius: 16px;
  color: #1c3b55;
  box-shadow: 0 24px 80px #0d263b55;
  overflow: hidden;
}
.staff-dialog-layout {
  display: grid;
  grid-template-columns: minmax(240px, 300px) minmax(0, 1fr);
  gap: 22px;
  align-items: start;
}
.staff-edit-pane {
  background: #f3f7fa;
  border: 1px solid #d5e2eb;
  border-radius: 12px;
  padding: 16px;
  min-width: 0;
}
.staff-evidence-pane {
  min-width: 0;
}
.staff-evidence-pane > h4 {
  margin: 0 0 12px;
  font-size: 15px;
  color: #214b68;
  border-left: 3px solid #227490;
  padding-left: 10px;
}
@media (max-width: 760px) {
  .staff-dialog-layout {
    grid-template-columns: 1fr;
    gap: 16px;
  }
}
.staff-dialog[open] {
  display: flex;
  flex-direction: column;
}
.staff-dialog::backdrop {
  background: #102b4866;
  backdrop-filter: blur(4px);
}
.staff-dialog header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 12px;
  padding: 20px 22px;
  background: #163c58;
  color: #fff;
  flex-shrink: 0;
  border-bottom: 3px solid #e7ae42;
}
.staff-dialog header small {
  font-size: 10px;
  color: #acd0df;
  letter-spacing: 1px;
}
.staff-dialog h3 {
  margin: 8px 0 0;
  font-size: 19px;
}
.dialog-body {
  padding: 22px;
  overflow-y: auto;
  min-height: 0;
}
.current-arrangement {
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 12px 14px;
  color: var(--tone-ink);
  background: var(--tone-bg);
  border-left: 4px solid var(--tone);
  border-radius: 7px;
  margin-bottom: 18px;
}
.current-arrangement strong {
  font-size: 13px;
}
.current-arrangement span {
  font-size: 11px;
}
.status-picker {
  display: flex;
  gap: 12px;
}
.status-picker button {
  flex: 1;
  display: grid;
  gap: 6px;
  padding: 18px 10px;
  border: 2px solid #dce4ed;
  text-align: center;
}
.status-picker b {
  font-size: 17px;
}
.status-picker small {
  font-size: 10px;
}
.status-picker .free {
  color: #176447;
  background: #e6f5ec;
}
.status-picker .busy {
  color: #ac3340;
  background: #fce9ec;
}
.status-picker button[aria-pressed='true'] {
  border-color: currentColor;
  box-shadow: inset 0 -3px currentColor;
}
.reason {
  display: grid;
  gap: 8px;
  margin-top: 18px;
  font-size: 12px;
  color: #4c667e;
}
.edit-hint,
.saved-meta {
  font-size: 11px;
  color: #667d92;
  line-height: 1.8;
  margin: 14px 0 0;
}
.saved-meta {
  padding-top: 12px;
  border-top: 1px dashed #d8e3ed;
}
.staff-dialog footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  padding: 16px 22px;
  border-top: 1px solid #dce5ee;
  flex-shrink: 0;
  background: #f7faff;
}
.dialog-body .error {
  margin: 12px 0 0;
}
button {
  border: 1px solid #cddae8;
  border-radius: 7px;
  padding: 9px 12px;
  background: #fff;
  color: #365775;
  font: inherit;
  font-size: 12px;
  cursor: pointer;
}
button:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
button:focus-visible {
  outline: 2px solid #277aa4;
  outline-offset: 2px;
}
button.primary,
button.this-week {
  background: #1e6786;
  color: #fff;
  border-color: #1e6786;
}
.staff-dialog header button {
  color: #d7e9f1;
  background: #ffffff0f;
  border-color: #ffffff33;
}
input {
  min-width: 0;
  border: 1px solid #c7d6e5;
  padding: 9px 10px;
  border-radius: 7px;
  color: #22415a;
  background: #fff;
  font: inherit;
  font-size: 12px;
}
@media (prefers-reduced-motion: reduce) {
  .staff-cell {
    transition: none;
  }
}
@media (max-width: 900px) {
  .staff-page {
    --staff-sticky-top: 42px;
  }
}
@container (max-width: 1000px) {
  .staff-cell {
    padding: 8px;
    min-height: 78px;
  }
  .cell-detail {
    font-size: 9px;
  }
  .staff-stats > div {
    padding: 12px 10px;
  }
  .name-col {
    width: 104px;
  }
  .position-col {
    width: 76px;
  }
}
@container (max-width: 760px) {
  .staff-head {
    gap: 8px 12px;
    padding: 12px 14px;
    flex-wrap: wrap;
  }
  h2 {
    font-size: 20px;
    letter-spacing: 0;
  }
  .week-controls {
    padding: 12px 16px;
  }
  .week-caption {
    text-align: left;
  }
  .week-picker {
    gap: 6px;
  }
  .week-picker label {
    flex-wrap: wrap;
  }
  .week-picker button {
    padding: 9px;
    font-size: 11px;
  }
  .staff-stats {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    margin-inline: 16px;
  }
  .staff-stats > div {
    border-bottom: 1px solid #dce5ee;
  }
  .staff-stats strong {
    font-size: 22px;
  }
  .legend {
    margin-inline: 16px;
    gap: 10px 14px;
  }
  .legend > small {
    margin-left: 0;
    width: 100%;
  }
  .staff-help,
  .warning,
  .error,
  .notice {
    margin: 12px 16px;
  }
  .staff-grid--full {
    padding: 12px;
    background: #eef3f8;
  }
  .staff-grid--full table,
  .staff-grid--full tbody {
    display: block;
  }
  .staff-grid--full colgroup {
    display: none;
  }
  .staff-grid--full thead {
    position: absolute;
    width: 1px;
    height: 1px;
    overflow: hidden;
    clip-path: inset(50%);
  }
  .staff-grid--full tr {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
    padding: 12px;
    background: #fff;
    border: 1px solid #cddae6;
    border-radius: 12px;
    margin-bottom: 12px;
    box-shadow: 0 3px 8px #18324c08;
  }
  .staff-grid--full th,
  .staff-grid--full td {
    border: 0;
    min-width: 0;
  }
  .staff-grid--full .staff-divider {
    display: block;
    padding: 0;
    background: transparent;
    border: 0;
    box-shadow: none;
    border-radius: 0;
    margin: 12px 0;
  }
  .staff-grid--full .staff-divider th {
    display: block;
    padding: 10px 6px;
    background: none;
    border-bottom: 2px solid #8db0c7;
  }
  .staff-grid--full .person-name,
  .staff-grid--full .position {
    padding: 2px 2px 6px;
    background: #fff;
  }
  .staff-grid--full .position {
    text-align: right;
  }
  .staff-grid--full .day-cell {
    padding: 0;
    background: none;
  }
  .staff-grid--full .staff-cell {
    min-height: 104px;
  }
  .mobile-date {
    display: block;
    font-size: 10px;
    line-height: 1.4;
  }
  .access {
    font-size: 10px;
    padding: 7px 9px;
  }
  .staff-footer {
    padding: 16px;
  }
}
@container (max-width: 380px) {
  .staff-head {
    flex-direction: column;
    gap: 12px;
  }
  .head-actions {
    justify-content: center;
    gap: 6px;
  }
  .head-actions :deep(.staff-head-button),
  .head-actions .access {
    padding-inline: 8px;
  }
  .staff-stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .week-picker label {
    order: -1;
    width: 100%;
  }
  .week-picker input {
    flex: 1;
  }
}
.staff-board--compact .staff-stats {
  display: flex;
  flex-wrap: wrap;
  gap: 5px 16px;
  margin-bottom: 6px;
  padding: 4px 0;
  border: 0;
}
.staff-board--compact .staff-stats > div {
  display: flex;
  align-items: center;
  gap: 5px;
  padding: 0;
  border: 0;
}
.staff-board--compact .staff-stats strong {
  font-size: 14px;
}
.staff-board--compact .legend {
  padding-block: 6px;
  gap: 4px 12px;
}
.staff-board--compact .staff-help {
  margin-block: 5px;
}
.compact-mixed-key {
  display: none;
}
.staff-grid--compact table {
  min-width: calc(78px + 44px * var(--staff-day-count));
}
.staff-grid--compact .name-col {
  width: clamp(78px, 15%, 148px);
}
.staff-grid--compact thead th {
  height: 36px;
}
.staff-grid--compact thead th b {
  font-size: 12px;
  letter-spacing: 0;
}
.staff-grid--compact thead small {
  margin-top: 2px;
}
.staff-grid--compact .staff-divider th {
  padding: 4px 10px;
  border-top-width: 2px;
  font-size: 11px;
}
.staff-grid--compact .person-name {
  padding: 2px 7px;
  font-size: 12px;
  overflow-wrap: anywhere;
}
.staff-grid--compact .person-name small {
  margin-top: 0;
}
.staff-grid--compact .self-badge {
  padding: 0 3px;
  margin-left: 3px;
  font-size: 9px;
}
.staff-grid--compact .day-cell {
  padding: 2px 3px;
}
.staff-grid--compact .staff-cell {
  min-height: 26px;
  flex-direction: row;
  align-items: center;
  gap: 2px;
  padding: 1px 2px;
  border-radius: 4px;
  border-left-width: 2px;
  white-space: nowrap;
}
.staff-grid--compact .staff-cell b {
  font-size: 11px;
}
.actual-mark {
  padding: 0 2px;
  border-radius: 2px;
  background: var(--tone-ink);
  color: #fff;
  font-size: 9px;
  line-height: 1.3;
}
@container (max-width: 760px) {
  .staff-kicker-en,
  .staff-board--compact .legend > span {
    display: none;
  }
  .compact-mixed-key {
    display: inline;
  }
  .staff-grid--compact {
    overflow-x: auto;
  }
  .staff-grid--compact thead th {
    position: static;
  }
  .staff-grid--compact thead em {
    display: none;
  }
  .staff-grid--compact .day-cell {
    padding-inline: 1px;
  }
  .staff-grid--compact .staff-cell {
    min-height: 32px;
  }
}
</style>
