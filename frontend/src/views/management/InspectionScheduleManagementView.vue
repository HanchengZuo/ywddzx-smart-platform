<template>
  <div class="lock-page">
    <header class="lock-hero">
      <div>
        <span>管理系统 / 巡检排班</span>
        <h2>巡检排班管理</h2>
        <p>按权限管理全员排班规则。各项设置分别保存。</p>
      </div>
      <button type="button" :disabled="busy" @click="load">重新读取</button>
    </header>

    <div v-if="error" class="lock-feedback error" role="alert">{{ error }}</div>
    <div v-if="loading" class="lock-feedback" role="status">正在读取排班规则…</div>
    <ScheduleCalendar v-if="policy?.can_manage_calendar" :key="calendarRefresh" />
    <section v-if="pendingPolicy" class="lock-config cycle-config" aria-labelledby="cycle-title">
      <header>
        <div>
          <h3 id="cycle-title">待办显示范围</h3>
          <p>适用于全员「今日安排」与「待办总览」，同步调整角标、进度和明细。</p>
        </div>
        <label class="cycle-toggle">
          <input v-model="currentCycleOnly" type="checkbox" role="switch" :disabled="busy" />
          仅显示本周期未完成任务
        </label>
      </header>
      <div class="cycle-preview">
        <strong>{{ currentCycleOnly ? '周期结束后隐藏未完成任务' : '跨周期继续显示未完成任务' }}</strong>
        <p>普通现场按季度、普通视频按月、计量年度任务按年。周期内已过排班日期的未完成任务仍会显示。</p>
      </div>
      <footer>
        <div aria-live="polite">
          <strong v-if="pendingDirty">有未保存的修改</strong>
          <strong v-else-if="pendingNotice">{{ pendingNotice }}</strong>
          <span v-else>只影响显示，不删除派工或巡检记录。</span>
          <small v-if="pendingPolicy.updated_at">上次保存：{{ pendingPolicy.updated_by || '未记录' }} · {{ pendingPolicy.updated_at }}</small>
        </div>
        <div class="lock-actions">
          <button type="button" :disabled="!pendingDirty || busy" @click="currentCycleOnly = pendingPolicy.current_cycle_only">撤销修改</button>
          <button class="save" type="button" :disabled="!pendingDirty || busy" @click="savePending">{{ savingPending ? '保存中…' : '保存显示范围' }}</button>
        </div>
      </footer>
    </section>
    <template v-if="policy?.can_manage_lock">
      <section class="lock-rules" aria-label="配置生效范围">
        <article><strong>不锁整站</strong><p>勾选的表有巡检记录后，站点仍可因其他未开始的检查表进入排班候选。</p></article>
        <article><strong>不重排已开始的表</strong><p>已登记的记录、对应检查表派工和视频异常免检规则仍受保护。</p></article>
        <article><strong>全局生效</strong><p>保存后刷新排班或重新生成智能方案，即按新规则筛选候选站。</p></article>
      </section>

      <section class="lock-config" aria-labelledby="lock-config-heading">
        <header>
          <div>
            <h3 id="lock-config-heading">整站锁定例外</h3>
            <p>勾选即加入例外，同一检查表适用于它所在的所有排班周期及版本。</p>
          </div>
          <span class="lock-count">已选 {{ selected.length }} 项</span>
        </header>
        <fieldset :disabled="busy">
          <legend class="sr-only">不参与整站锁定的检查表</legend>
          <label v-for="item in policy.checklists" :key="item.id" class="checklist-tile"
            :class="{ selected: selected.includes(item.id) }">
            <input v-model="selected" type="checkbox" :value="item.id" />
            <span>
              <strong>{{ item.name }}</strong>
              <small>{{ item.modes.map(mode => modeLabels[mode]).join(' · ') }}</small>
            </span>
          </label>
          <p v-if="!policy.checklists.length" class="lock-empty">暂无启用且可用于排班的检查表。</p>
        </fieldset>
        <p v-if="inactiveIds.length" class="lock-inactive">
          {{ inactiveIds.length }} 项已保存例外暂不在排班中，当前不生效。
          <button type="button" :disabled="busy" @click="selected = selected.filter(id => !inactiveIds.includes(id))">移出这些例外</button>
        </p>
        <footer>
          <div aria-live="polite">
            <strong v-if="dirty">有未保存的修改</strong>
            <strong v-else-if="notice">{{ notice }}</strong>
            <span v-else>当前规则已同步</span>
            <small>{{ policy.updated_at ? `上次保存：${policy.updated_by || '未记录'} · ${policy.updated_at}` : '尚未设置例外，沿用系统默认规则。' }}</small>
          </div>
          <div class="lock-actions">
            <button type="button" :disabled="!dirty || busy" @click="selected = [...policy.exempt_table_ids]">撤销修改</button>
            <button class="save" type="button" :disabled="!dirty || busy" @click="save">{{ saving ? '保存中…' : '保存规则' }}</button>
          </div>
        </footer>
      </section>
    </template>
  </div>
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import axios from 'axios'
import ScheduleCalendar from '@/components/ScheduleCalendar.vue'

const endpoint = '/api/management/inspection-schedule'
const policy = ref(null)
const calendarRefresh = ref(0)
const pendingPolicy = ref(null)
const currentCycleOnly = ref(true)
const pendingDirty = computed(() => pendingPolicy.value && currentCycleOnly.value !== pendingPolicy.value.current_cycle_only)
const pendingNotice = ref('')
const savingPending = ref(false)
const selected = ref([])
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const busy = computed(() => loading.value || saving.value || savingPending.value)
const modeLabels = { offline: '季度现场', online: '月度视频', annual: '计量年度' }
const inactiveIds = computed(() => selected.value.filter(id => !policy.value?.checklists.some(item => item.id === id)))
const dirty = computed(() => policy.value?.can_manage_lock && (selected.value.length !== policy.value.exempt_table_ids.length ||
  selected.value.some(id => !policy.value.exempt_table_ids.includes(id))))

function apply(data) {
  policy.value = data
  selected.value = [...(data.exempt_table_ids || [])]
}

async function savePending() {
  if (!pendingDirty.value || busy.value) return
  savingPending.value = true
  error.value = pendingNotice.value = ''
  try {
    const { data } = await axios.put(endpoint, {
      revision: pendingPolicy.value.revision, current_cycle_only: currentCycleOnly.value,
    })
    pendingPolicy.value = data.pending_policy
    pendingNotice.value = '待办显示范围已保存'
    window.dispatchEvent(new Event('inspection-sign-pending-refresh'))
  } catch (err) {
    error.value = err.response?.data?.error || '无法保存待办显示范围，请稍后重试。'
  } finally {
    savingPending.value = false
  }
}

async function load() {
  if (busy.value) return
  loading.value = true
  error.value = notice.value = ''
  try {
    const { data } = await axios.get(endpoint)
    apply(data)
    calendarRefresh.value++
    pendingPolicy.value = data.pending_policy
    currentCycleOnly.value = data.pending_policy?.current_cycle_only ?? true
    pendingNotice.value = ''
  } catch (err) {
    if ([401, 403].includes(err.response?.status)) {
      policy.value = pendingPolicy.value = null
    }
    error.value = err.response?.data?.error || '无法读取排班规则，请稍后重试。'
  } finally {
    loading.value = false
  }
}

async function save() {
  if (!dirty.value || busy.value) return
  saving.value = true
  error.value = notice.value = ''
  try {
    const { data } = await axios.put(endpoint, { revision: policy.value.revision, exempt_table_ids: selected.value })
    apply(data)
    notice.value = '规则已保存'
    window.dispatchEvent(new Event('inspection-schedule-changed'))
  } catch (err) {
    error.value = err.response?.data?.error || '无法保存排班规则，请稍后重试。'
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<style scoped>
.lock-page { --ink:#183a4c; --muted:#486477; --line:#d4e1e9; --accent:#146b65; display:grid; gap:16px; color:var(--ink); }
.lock-hero { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; padding:24px; border-radius:15px; background:linear-gradient(125deg,#12334d,#1b676e); color:#fff; }
.lock-hero span { color:#c3e9ed; font-size:13px; }
.lock-hero h2 { margin:5px 0 8px; font-size:25px; }
.lock-hero p { margin:0; color:#e2f1f3; }
.lock-rules { display:grid; grid-template-columns:repeat(3,minmax(0,1fr)); gap:10px; }
.lock-rules article, .lock-config, .lock-feedback { border:1px solid var(--line); border-radius:12px; background:#fff; padding:14px; }
.lock-rules article { border-top:3px solid #2f8f88; background:#f8fbfc; }
.lock-rules p, .lock-config header p { margin:5px 0 0; color:var(--muted); font-size:13px; line-height:1.65; }
.lock-config { padding:18px; }
.lock-config header, .lock-config footer { display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; }
.lock-config h3 { margin:0; font-size:18px; }
.cycle-toggle { display:flex; align-items:center; gap:10px; cursor:pointer; font-size:14px; font-weight:650; }
.cycle-toggle input { appearance:none; margin:0; width:42px; height:24px; border-radius:20px; padding:3px; background:#64788a; cursor:pointer; }
.cycle-toggle input::before { content:''; display:block; width:18px; height:18px; border-radius:50%; background:#fff; transition:transform .16s ease; }
.cycle-toggle input:checked { background:var(--accent); }
.cycle-toggle input:checked::before { transform:translateX(18px); }
.cycle-toggle input:focus-visible { outline:3px solid #459ace; outline-offset:3px; }
.cycle-preview { margin:14px 0; padding:12px 14px; border-left:3px solid var(--accent); background:#f0f8f7; font-size:14px; }
.cycle-preview p { margin:4px 0 0; color:var(--muted); line-height:1.65; font-size:13px; }
.lock-count { padding:5px 10px; border-radius:999px; color:var(--accent); background:#e3f3ee; font-size:13px; font-weight:700; }
fieldset { display:grid; grid-template-columns:repeat(auto-fit,minmax(min(240px,100%),1fr)); gap:9px; min-width:0; border:0; padding:0; margin:15px 0; }
.sr-only { position:absolute; width:1px; height:1px; overflow:hidden; clip-path:inset(50%); white-space:nowrap; }
.checklist-tile { display:flex; gap:9px; align-items:flex-start; padding:10px; border:1px solid var(--line); border-radius:8px; cursor:pointer; }
.checklist-tile:hover, .checklist-tile:focus-within { border-color:#438b85; }
.checklist-tile.selected { background:#edf8f3; border-color:#80b8a8; }
.checklist-tile input { margin:3px 0 0; accent-color:var(--accent); }
.checklist-tile strong { font-size:14px; }
.checklist-tile small, footer small { display:block; margin-top:4px; color:var(--muted); font-size:12px; }
.lock-config footer { padding-top:12px; border-top:1px solid var(--line); font-size:13px; }
.lock-actions { display:flex; gap:8px; }
.lock-page button { min-height:36px; padding:5px 12px; border:1px solid var(--line); border-radius:8px; color:var(--ink); background:#fff; font:inherit; font-weight:650; cursor:pointer; }
.lock-page button.save { color:#fff; background:var(--accent); border-color:var(--accent); }
.lock-page button:disabled { opacity:.55; cursor:not-allowed; }
.lock-feedback.error { border-color:#e1a5a2; background:#fff4f2; color:#932d28; }
.lock-inactive, .lock-empty { color:var(--muted); font-size:13px; }
@media (max-width:680px) {
  .lock-rules { grid-template-columns:1fr; }
  .lock-hero, .lock-config { padding:14px; }
}
</style>
