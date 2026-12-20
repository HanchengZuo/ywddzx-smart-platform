<template>
  <div v-if="allowed" class="scheduling-page">
    <section class="coverage-console surface" aria-label="检查类型与统计周期">
      <header class="scheduling-header">
        <div class="heading-copy">
          <span class="page-kicker">排班系统 / 巡检覆盖</span>
          <h2>巡检进度地图</h2>
          <p>查看未锁定站点，核对已锁定站点还缺哪些检查表。</p>
        </div>
        <div class="sync-status" :class="{ busy:loading, warning:error || !online }" role="status" aria-live="polite">
          <i aria-hidden="true"></i><strong>{{ syncText }}</strong>
          <small v-if="result" :title="updatedAt">核对于 {{ updatedTime }}</small>
          <small v-else>选择周期后自动更新</small>
        </div>
      </header>

      <div class="period-section-heading"><strong><span aria-hidden="true">01</span>选择检查周期</strong><span>选好即更新，无需手动刷新</span></div>
      <div class="period-controls">
        <div class="mode-picker" role="group" aria-label="检查类型">
          <button type="button" :aria-pressed="draft.mode === 'offline'" :class="{ active:draft.mode === 'offline' }" @click="draft.mode = 'offline'"><strong>现场检查</strong><span>按季度</span></button>
          <button type="button" :aria-pressed="draft.mode === 'annual'" :class="{ active:draft.mode === 'annual' }" @click="draft.mode = 'annual'"><strong>计量检查</strong><span>按年度</span></button>
          <button type="button" :aria-pressed="draft.mode === 'online'" :class="{ active:draft.mode === 'online' }" @click="draft.mode = 'online'"><strong>视频检查</strong><span>按月</span></button>
        </div>
        <div class="period-fields">
          <label>年份<select v-model.number="draft.year" aria-label="年份"><option v-for="year in yearOptions" :key="year" :value="year">{{ year }} 年</option></select></label>
          <label v-if="draft.mode === 'offline'">季度<select v-model.number="draft.quarter" aria-label="季度"><option v-for="q in 4" :key="q" :value="q">第 {{ q }} 季度</option></select></label>
          <label v-else-if="draft.mode === 'online'">月份<select v-model.number="draft.month" aria-label="月份"><option v-for="m in 12" :key="m" :value="m">{{ m }} 月</option></select></label>
        </div>
        <div class="period-note">
          <strong>{{ requestedLabel }}</strong>
          <p><span class="automatic-tag">统计口径</span><template v-if="draft.mode === 'annual'">计量现场有记录即计入；监控未运行站也可凭已确认的计量视频记录计入。同站全年只计一次。</template><template v-else>只有例外表产生记录时，站点仍可排班。其他排班表一旦有记录即锁站。</template></p>
        </div>
      </div>

      <div class="stats-heading"><strong>本周期进度概览</strong><span v-if="result">{{ result.period.label }} · {{ modeLabels[result.period.mode] }} · {{ region || '全部可见片区' }}<b v-if="loading && pendingChange">暂为上一周期数据</b></span><span v-else>等待周期数据</span></div>
      <section class="coverage-stats" aria-label="站点锁定统计" :aria-busy="loading">
        <article><span>纳入排班站点</span><strong>{{ result ? summary.total : '—' }}<small>座</small></strong><p>{{ displayMode === 'annual' ? '沿用现场巡检计划的站点范围' : '已启用对应类型的巡检计划' }}</p></article>
        <article class="lock-split">
          <div><span>已锁定</span><strong>{{ result ? summary.checked : '—' }}</strong></div>
          <div><span>未锁定</span><strong>{{ result ? summary.remaining : '—' }}</strong></div>
          <p>站点数（座）</p>
        </article>
        <article class="progress-card"><div><span>本周期锁定率</span><strong>{{ result ? rate : '—' }}<small>%</small></strong><p>{{ result ? summary.checked + ' / ' + summary.total + ' 座' : '正在核对锁站规则' }}</p></div><i class="coverage-ring" :style="{ '--coverage':rate + '%' }" aria-hidden="true"></i></article>
        <article class="progress-card completion-card">
          <div><span>本周期完成率</span>
            <strong>{{ completionRate ?? '—' }}<small v-if="completionRate != null">%</small></strong>
            <p v-if="completionRate != null">{{ completionLabels[displayMode] }} {{ summary.completed }} / {{ summary.total }} 座</p>
            <p v-else>{{ completionHint }}</p>
          </div>
          <i v-if="completionRate != null" class="coverage-ring" :style="{ '--coverage':completionRate + '%' }" aria-hidden="true"></i>
        </article>
      </section>
      <div v-if="loading" class="sync-line" aria-hidden="true"></div>
    </section>

    <p v-if="error" class="data-error" role="alert">{{ error }}<span v-if="result"> 当前保留 {{ result.period.label }} 的{{ modeLabels[result.period.mode] }}结果。</span></p>
    <p v-else-if="!online" class="offline-note" role="status">网络已断开，暂时保留上次结果；恢复连接后将自动核对。</p>

    <section v-if="result" class="coverage-workspace surface" :aria-busy="loading">
      <header class="workspace-header">
        <div><span class="result-label">02 / 站点分布与清单</span><h3>{{ modeLabels[result.period.mode] }} · {{ result.period.label }}</h3><p>{{ result.period.date_from }} — {{ result.period.date_to }}</p></div>
        <div class="station-switch" role="group" aria-label="站点进度">
          <button type="button" :aria-pressed="!incomplete" @click="incomplete = false">未锁定 <span>{{ summary.remaining }}</span></button>
          <button type="button" :aria-pressed="incomplete" @click="incomplete = true">已锁定未完成 <span>{{ incompleteCount(summary) }}</span></button>
        </div>
      </header>
      <p v-if="loading && pendingChange" class="sync-notice" role="status"><i aria-hidden="true"></i>正在切换至 {{ requestedLabel }}，下方暂时保留上一周期结果。</p>
      <p v-if="!result.has_tables" class="coverage-callout">当前账号可见范围内没有此类型的检查表，暂不判断站点锁定状态。请联系管理员核对巡检记录的检查表范围。</p>
      <p v-else-if="!summary.total" class="coverage-callout">当前范围没有启用对应巡检计划的可见站点，请核对站点计划纳入设置及账号数据范围。</p>
      <p v-else-if="unavailable" class="coverage-callout">当前范围的检查表数据不完整，无法核对未完成站点。请核对检查表权限和启用状态。</p>
      <p v-else-if="!incomplete && summary.remaining === 0" class="coverage-callout complete">当前范围内的站点均已锁定，本周期暂无未锁定站点。</p>
      <p v-if="missingCoordinates" class="coverage-callout">{{ missingCoordinates }} 座{{ viewLabel }}站点缺少有效坐标，已计入统计并保留在清单中，但不显示图钉。</p>

      <div class="workspace-filters">
        <label><span>站点所属地</span><select v-model="region" aria-label="站点所属地"><option value="">全部可见片区</option><option v-for="item in result.regions" :key="item.region" :value="item.region">{{ item.region }}（{{ viewLabel }} {{ incomplete ? incompleteCount(item) : item.remaining }}）</option></select></label>
        <label class="station-search"><span>{{ incomplete ? '查找站点或检查表' : '快速查找站点' }}</span><input v-model.trim="keyword" type="search" maxlength="120" :placeholder="incomplete ? '输入站名、片区、地址或检查表名称' : '输入站名、片区或地址'" /></label>
        <div class="filter-meta"><strong>{{ countLabel }}<small>座{{ viewLabel }}</small></strong><span>地图与清单同步筛选</span></div>
        <button v-if="region || keyword" type="button" class="clear-filters" @click="clearFilters">清空筛选</button>
      </div>
      <div class="filter-context"><div v-if="region || mapKeyword" class="scope-chips" aria-label="当前地图筛选"><button v-if="region" type="button" aria-label="清除片区筛选" @click="region = ''">片区：{{ region }}<span aria-hidden="true">×</span></button><button v-if="mapKeyword" type="button" aria-label="清除关键词筛选" @click="keyword = ''">关键词：{{ mapKeyword }}<span aria-hidden="true">×</span></button></div><small>关键词仅筛选地图和清单，不改变上方锁站统计。</small></div>

      <div class="map-list-grid">
        <SchedulingMapCanvas ref="coverageMap" :stations="visibleStations" :incomplete="incomplete" :viewport-key="viewportKey" :selected-id="selectedId" @select="selectedId = $event" />
        <aside class="station-list-panel" :aria-label="viewLabel + '站点清单'">
          <header><div><span class="list-kicker">点击清单，同步定位</span><h4>{{ viewLabel }}站点</h4></div><span class="list-count">{{ countLabel }}<small>座</small></span></header>
          <div class="station-list" :key="viewportKey">
            <button v-for="(station,index) in visibleStations" :key="station.station_id" type="button" class="station-row" :class="{ selected:String(selectedId) === String(station.station_id), unlocated:!stationCoordinates(station) }" :aria-pressed="String(selectedId) === String(station.station_id)" @click="selectStation(station)">
              <span class="station-number">{{ String(index + 1).padStart(2,'0') }}</span>
              <span class="station-copy">
                <strong>{{ station.station_name }}<em v-if="station.status === '停业'">停业</em></strong>
                <span>{{ station.region }}</span>
                <small :title="station.address || '未填写地址'">{{ station.address || '未填写地址' }}</small>
                <template v-if="incomplete">
                  <span v-if="stationGapNote(station)" class="gap-note">{{ stationGapNote(station) }}</span>
                  <span v-for="gap in station.gaps" :key="gap.key" class="gap-row">
                    <span :class="gap.status">{{ gapLabels[gap.status] }}</span>{{ gap.name }}
                  </span>
                </template>
                <b>{{ stationCoordinates(station) ? '定位到地图 ↗' : '缺少坐标 · 保留在清单中' }}</b>
              </span>
            </button>
            <div v-if="!visibleStations.length" class="list-empty" :class="{ complete:result.has_tables && summary.total > 0 && !mapKeyword && !unavailable }">
              <strong>{{ emptyMessage }}</strong>
              <p v-if="mapKeyword && !unavailable">可尝试其他关键词，或清空筛选。</p>
            </div>
          </div>
        </aside>
      </div>
      <p v-if="selectionNote" class="selection-note" role="status">{{ selectionNote }}</p>
    </section>
    <section v-else class="initial-loading surface" role="status" :aria-busy="loading">
      <div class="skeleton-title"></div><p>{{ loading ? '正在核对本周期的站点与巡检记录…' : '暂时无法显示锁站数据，请检查网络或账号权限。' }}</p><div class="skeleton-map" aria-hidden="true"><div></div><aside><i></i><i></i><i></i></aside></div>
    </section>

    <details class="methodology surface">
      <summary><span>统计口径与数据说明</span><small>锁站不等于完成巡检</small><b class="methodology-toggle" aria-hidden="true"></b></summary>
      <p>按巡检日期判断所属周期，现场按自然季度、计量按自然年、视频按自然月。仅统计排班名单中已启用对应计划的站点，沿用当前账号可见的站点、片区和检查表范围。</p>
      <p>「巡检排班管理」中勾选的例外表不会触发整站锁定。例外表本身已有记录时不能重复安排，其他未开始的表仍可排班。</p>
      <p>非例外排班表有巡检记录即锁站，空表和视频待确认记录也算已开始。视频任务是否完成，仍以检查人确认结果为准。</p>
      <p v-if="displayMode === 'offline'">现场完成率 = 本季度所有应检现场表均有巡检记录的站点数 ÷ 纳入现场排班的站点数。空表也算记录，不要求审核或签名。锁站例外表仍需检查，年度计量表单独统计。</p>
      <p v-if="displayMode === 'online'">视频完成率 = 本月三张视频表（质量安全环保、计量稽查、现场检查明细）均已确认完成的站点数 ÷ 纳入视频排班的站点数。仅锁站、异常免检或部分确认均不视为完成。</p>
      <p v-if="displayMode === 'annual'">计量完成率 = 年内完成任一适用计量检查的站点数 ÷ 纳入计量排班的站点数。计量现场有记录即完成；计量视频仅适用于监控未运行站点，须由检查人确认完成。联动锁站和仅派工均不计入完成。</p>
      <p>现场排班与计量年度任务在同站、同日、同组关联时，关联任务也按锁站规则判断。已登记整站视频异常的站点，本月不再进入视频排班候选。</p>
      <p>更改检查类型、年份或季度／月份后自动更新；快速切换会合并请求，已查看周期在当前页面内短时缓存30秒。页面可见且联网时每分钟自动核对，后台或断网时暂停；失败后会延长重试间隔，恢复连接或返回页面时自动检查。数据以标注的核对时间为准。</p>
      <p>片区和关键词在本页即时筛选，不增加数据库查询；关键词不改变上方片区锁站统计。更新内容不变时保持地图位置；本页面不绘制区域圈，只提供排班参考，不会自动派工、删除记录或修改巡检计划。</p>
    </details>
  </div>
  <div v-else class="surface denied">当前账号无权查看巡检进度地图，请联系管理员授权。</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import axios from 'axios'
import SchedulingMapCanvas from '@/components/SchedulingMapCanvas.vue'
import { coverageQuery, currentCoveragePeriod, filterUncoveredStations, stationCoordinates, gapLabels, stationGapNote } from '@/utils/schedulingCoverage'
import { createCoverageLoader, coverageKey } from '@/utils/schedulingCoverageLoader'
import { createAdaptivePolling } from '@/utils/adaptivePolling'

let permissions = {}
try { permissions = JSON.parse(localStorage.getItem('permissions') || '{}') } catch { /* Route guard verifies authorization again. */ }
const allowed = (localStorage.getItem('role') || localStorage.getItem('user_role')) === 'root' || Boolean(permissions.view_scheduling_map)
const draft = ref(currentCoveragePeriod())
const yearOptions = Array.from({ length:101 }, (_, index) => 2100 - index)
const result = ref(null)
const loading = ref(false)
const error = ref('')
const blocked = ref(false)
const online = ref(navigator.onLine)
const region = ref('')
const incomplete = ref(false)
const viewLabel = computed(() => incomplete.value ? '已锁定未完成' : '未锁定')
const keyword = ref('')
const mapKeyword = ref('')
const selectedId = ref('')
const coverageMap = ref(null)
const selectionNote = ref('')
let keywordTimer = null
const summary = computed(() => result.value?.regions.find(item => item.region === region.value) || result.value?.summary || { total:0,checked:0,remaining:0,missing_coordinates:0 })
const rate = computed(() => summary.value.total ? Math.round(summary.value.checked / summary.value.total * 1000) / 10 : 0)
const modeLabels = { offline: '现场', annual: '计量', online: '视频' }
const completionLabels = { offline: '全表已检查', annual: '年度已覆盖', online: '全表确认' }
const displayMode = computed(() => result.value?.period.mode ?? draft.value.mode)
const completionRate = computed(() => {
  const { completed, total } = summary.value
  return total && completed != null ? Math.round(completed / total * 1000) / 10 : null
})
const completionHint = computed(() => {
  if (!result.value) return '正在核对巡检记录'
  if (result.value.has_tables && !summary.value.total) return '暂无纳入站点'
  return '可核对的' + modeLabels[displayMode.value] + '表不完整'
})
const incompleteCounts = computed(() => {
  const counts = new Map()
  for (const row of result.value?.incomplete_stations || []) {
    counts.set(row.region, (counts.get(row.region) || 0) + 1)
  }
  return counts
})
function incompleteCount(scope) {
  const rows = result.value?.incomplete_stations
  if (!Array.isArray(rows) || (scope.total && scope.completed == null)) return '—'
  return scope.region ? incompleteCounts.value.get(scope.region) || 0 : rows.length
}
const unavailable = computed(() => incomplete.value && incompleteCount(summary.value) === '—')
const activeStations = computed(() => incomplete.value
  ? (unavailable.value ? [] : result.value?.incomplete_stations || [])
  : result.value?.stations || [])
const visibleStations = computed(previous => {
  const rows = filterUncoveredStations(activeStations.value, region.value, mapKeyword.value)
  return previous?.length === rows.length && rows.every((row, index) => row === previous[index]) ? previous : rows
})
const countLabel = computed(() => unavailable.value ? '—' : visibleStations.value.length)
const missingCoordinates = computed(() => visibleStations.value.filter(row => !stationCoordinates(row)).length)
const emptyMessage = computed(() => {
  if (!result.value?.has_tables) return '暂无可核对的检查表'
  if (!summary.value.total) return '当前范围暂无纳入计划的站点'
  if (unavailable.value) return '暂时无法核对未完成站点'
  if (mapKeyword.value) return '未找到匹配站点'
  return incomplete.value ? '本周期暂无已锁定未完成的站点' : '本周期当前范围已全部锁定'
})
const requestedKey = computed(() => {
  try { return coverageKey(draft.value) } catch { return '' }
})
const requestedLabel = computed(() => {
  const { mode, year, quarter, month } = draft.value
  const unit = mode === 'offline' ? `第${quarter}季度` : mode === 'online' ? `${month}月` : ''
  return `${year}年${unit}的${modeLabels[mode]}检查`
})
const pendingChange = computed(() => result.value && requestedKey.value !== coverageKey(result.value.period))
const viewportKey = computed(() => JSON.stringify([result.value ? coverageKey(result.value.period) : '', incomplete.value, region.value, mapKeyword.value]))
const updatedAt = computed(() => result.value?.generated_at ? new Date(result.value.generated_at).toLocaleString('zh-CN', { timeZone:'Asia/Shanghai',hour12:false }) : '—')
const updatedTime = computed(() => result.value?.generated_at ? new Date(result.value.generated_at).toLocaleTimeString('zh-CN', { timeZone:'Asia/Shanghai',hour12:false }) : '—')
const syncText = computed(() => blocked.value ? '访问权限已变化' : !online.value ? '离线保留结果' : loading.value ? (pendingChange.value ? '正在切换周期' : '正在核对数据') : error.value ? '等待自动重试' : '自动同步已开启')

const loader = createCoverageLoader({
  fetchCoverage: async (query, signal) => (await axios.get('/api/scheduling-map', { params:query,signal,timeout:15000 })).data,
  onChange(state) {
    const next = state.result
    if (next && next !== result.value) {
      const changed = !result.value || coverageKey(next.period) !== coverageKey(result.value.period)
      result.value = next
      if (region.value && !next.regions.some(item => item.region === region.value)) region.value = ''
      if (changed || (selectedId.value && !visibleStations.value.some(item => String(item.station_id) === String(selectedId.value)))) {
        selectedId.value = ''
        selectionNote.value = ''
      }
    } else if (!next) result.value = null
    loading.value = state.loading
    error.value = state.error
    blocked.value = state.blocked
  },
})
const polling = createAdaptivePolling({
  task: async () => { if (!await loader.refresh()) throw new Error('Coverage refresh failed') },
  canRun: () => allowed && !document.hidden && navigator.onLine && !blocked.value,
})
function syncAutoRefresh() {
  online.value = navigator.onLine
  if (document.hidden || !online.value || blocked.value) polling.pause()
  else polling.start({ immediate:true })
}
function selectStation(station) {
  selectedId.value = station.station_id
  coverageMap.value?.focus(station)
  selectionNote.value = stationCoordinates(station) ? '已定位：' + station.station_name : station.station_name + ' 缺少有效坐标，请联系管理员在站点资料中补充。'
}
function clearFilters() {
  region.value = ''
  keyword.value = ''
}
watch(requestedKey, () => { if (allowed) loader.select(draft.value) })
watch(keyword, () => {
  clearTimeout(keywordTimer)
  keywordTimer = setTimeout(() => { mapKeyword.value = keyword.value }, 120)
})
watch([region, keyword, incomplete], () => { selectedId.value = ''; selectionNote.value = '' })
watch(blocked, value => { if (value) polling.pause() })
onMounted(() => {
  if (!allowed) return
  loader.select(coverageQuery(draft.value), { immediate:true })
  polling.start()
  document.addEventListener('visibilitychange', syncAutoRefresh)
  window.addEventListener('focus', syncAutoRefresh)
  window.addEventListener('online', syncAutoRefresh)
  window.addEventListener('offline', syncAutoRefresh)
})
onBeforeUnmount(() => {
  loader.dispose()
  polling.dispose()
  clearTimeout(keywordTimer)
  document.removeEventListener('visibilitychange', syncAutoRefresh)
  window.removeEventListener('focus', syncAutoRefresh)
  window.removeEventListener('online', syncAutoRefresh)
  window.removeEventListener('offline', syncAutoRefresh)
})
</script>

<style scoped src="../../styles/schedulingMap.css"></style>
