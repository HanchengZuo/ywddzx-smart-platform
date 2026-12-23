<template>
  <div class="feedback-page page-shell">
    <header class="masthead">
      <svg class="illustration" viewBox="0 0 340 140" fill="none" aria-hidden="true">
        <g stroke="currentColor">
          <circle cx="172" cy="72" r="134" opacity=".2"/>
          <circle cx="172" cy="72" r="103" opacity=".35" stroke-dasharray="2 5"/>
          <circle cx="172" cy="72" r="75" opacity=".3"/>
          <circle cx="70" cy="62" r="3" fill="currentColor"/>
          <circle cx="235" cy="31" r="2.5" fill="currentColor"/>
          <path d="M97 38h10m-5-5v10m155 56h12m-6-6v12" stroke-width="2"/>
        </g>
        <g stroke-width="2.5" stroke-linejoin="round">
          <path d="M162 62h47q11 0 11 11v16q0 11-11 11v13l-17-13h-30q-11 0-11-11V73q0-11 11-11Z"
            stroke="#fed891" fill="#acdcce" fill-opacity=".12" transform="rotate(8 187 88)"/>
          <path d="M126 35h53q12 0 12 12v24q0 12-12 12h-31l-20 15V83q-14 0-14-12V47q0-12 12-12Z"
            stroke="#b1e7de" fill="#196574" transform="rotate(-7 159 62)"/>
        </g>
        <g fill="#b1e7de"><circle cx="137" cy="61" r="3"/><circle cx="152" cy="59" r="3"/><circle cx="167" cy="57" r="3"/></g>
      </svg>
      <h2>系统反馈</h2>
      <div class="stats">
        <span>公开反馈 <b>{{ summary?.total ?? '–' }}</b></span>
        <span>已采纳 <b>{{ summary?.accepted ?? '–' }}</b></span>
        <span>讨论 <b>{{ summary?.comments ?? '–' }}</b></span>
      </div>
      <button type="button" class="write fb-btn" aria-haspopup="dialog" @click="openPanel(0)">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 5H5a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-7m-1-9a2.5 2.5 0 0 1 3.5 3.5L12 16l-5 1 1-5Z"/></svg>
        {{ hasDraft ? '继续编辑草稿' : '提交反馈' }}
      </button>
    </header>

    <section ref="board" class="board" aria-label="反馈列表">
      <div class="tools">
        <div class="tabs">
          <button v-for="tab in tabs" :key="tab.value" type="button" :aria-pressed="filters.scope === tab.value"
            @click="setScope(tab.value)">{{ tab.label }} <small v-if="summary">{{ summary[tab.count] }}</small></button>
        </div>
        <div class="sorting">
          <select v-model="filters.sort" aria-label="反馈排序" @change="load(1)">
            <option value="newest">最新发布</option>
            <option value="oldest">最早发布</option>
            <option value="discussed">讨论最多</option>
          </select>
          <button class="refresh" type="button" title="刷新列表" aria-label="刷新列表" :disabled="loading" @click="load(page)">
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M21 10a9 9 0 1 0-2 8M21 4v6h-6"/></svg>
          </button>
        </div>
      </div>

      <form class="filters" role="search" @submit.prevent="load(1)">
        <div class="search">
          <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.8" cy="10.8" r="7.5"/><path d="m16.5 16.5 5 5"/></svg>
          <input v-model="filters.keyword" class="fb-input" type="search" aria-label="搜索反馈" maxlength="120"
            enterkeyhint="search" placeholder="搜索标题、说明、提交人或编号" />
        </div>
        <button type="button" class="toggle" aria-controls="feedback-options" :aria-expanded="expanded"
          :class="{ active: optionCount || expanded }" @click="expanded = !expanded">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 5h18l-7 8v6l-4 2v-8Z"/></svg>
          {{ expanded ? '收起' : '筛选' }}<b v-if="optionCount">{{ optionCount }}</b>
        </button>
        <div id="feedback-options" :class="{ expanded }">
          <select v-model="filters.feedback_type" class="fb-input" aria-label="反馈类型" @change="load(1)">
            <option value="">全部类型</option>
            <option v-for="type in feedbackTypes" :key="type">{{ type }}</option>
          </select>
          <select v-model="filters.module" class="fb-input" aria-label="问题模块" @change="load(1)">
            <option value="">全部模块</option>
            <option v-for="name in modules" :key="name">{{ name }}</option>
          </select>
          <select v-model="filters.status" class="fb-input" aria-label="采纳状态" @change="load(1)">
            <option value="">全部状态</option>
            <option value="accepted">已采纳</option>
            <option value="pending">未采纳</option>
          </select>
          <button type="button" class="reset" @click="resetFilters">重置</button>
        </div>
      </form>

      <div v-if="filtering && !loadError" class="matches" role="status">
        <template v-if="loading">正在查找…</template>
        <template v-else>符合条件 <b>{{ total }}</b> 条</template>
      </div>
      <div class="rows" :class="{ loading }" :aria-busy="loading">
        <div v-if="loadError" class="empty" role="alert">
          <strong>{{ loadError }}</strong>
          <button class="fb-btn" type="button" @click="load(retry.page, retry.size)">重新加载</button>
        </div>
        <div v-else-if="!summary && loading" class="empty" role="status">正在加载反馈…</div>
        <div v-else-if="!items.length" class="empty">
          <strong>{{ filtering ? '没有找到匹配的反馈' : filters.scope === 'mine' ? '你还没有提交过反馈' : '暂时没有公开反馈' }}</strong>
          <button v-if="filtering" type="button" class="fb-btn" @click="resetFilters">清除筛选</button>
          <button v-else type="button" class="fb-btn" @click="openPanel(0)">{{ hasDraft ? '继续编辑草稿' : '提交第一条反馈' }}</button>
        </div>
        <template v-else>
          <button v-for="item in items" :key="item.id" type="button" class="row" aria-haspopup="dialog" @click="openPanel(item.id)">
            <span class="row-topic">
              <span class="fb-type" :data-type="item.feedback_type">{{ item.feedback_type }}</span>
              <span class="title">
                <strong>{{ item.title }}</strong>
                <span v-if="item.title_ai_generated" class="ai" title="AI生成标题" aria-label="AI生成标题">AI</span>
              </span>
            </span>
            <span class="excerpt">{{ item.excerpt }}</span>
            <span class="meta">
              <span class="module">{{ item.module }}</span>
              <span class="name">{{ item.author_name || '未知用户' }}</span>
              <time>{{ item.created_at }}</time>
            </span>
            <span class="fb-status" :class="{ accepted: item.is_accepted }">{{ item.is_accepted ? '已采纳' : '未采纳' }}</span>
            <span class="counts">
              <span v-if="item.screenshot_count" :title="`${item.screenshot_count} 张截图`" :aria-label="`${item.screenshot_count} 张截图`">
                <svg viewBox="0 0 24 24" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="3"/><path d="m4 17 5-5 4 4 3-3 5 5"/><circle cx="16.5" cy="8.5" r="1.2"/></svg>
                {{ item.screenshot_count }}
              </span>
              <span :title="`${item.comment_count} 条讨论`" :aria-label="`${item.comment_count} 条讨论`">
                <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 4h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3h-7l-6 4v-4a3 3 0 0 1-2-3V7a3 3 0 0 1 3-3ZM8 10h8m-8 4h4"/></svg>
                {{ item.comment_count }}
              </span>
            </span>
            <svg class="arrow" viewBox="0 0 20 20" aria-hidden="true"><path d="m8 5 5 5-5 5"/></svg>
          </button>
        </template>
      </div>
      <FeedbackPager v-if="total && !loadError" :page="page" :size="pageSize" :sizes="sizes"
        :pages="pages" :total="total" :busy="loading" @change="changePage" />
    </section>

    <div v-if="notice" class="notice" role="status">{{ notice }}</div>
    <dialog ref="panel" aria-labelledby="feedback-panel-title" @cancel.prevent="closePanel" @click.self="closePanel">
      <div class="panel-inner">
        <header>
          <h3 id="feedback-panel-title">{{ panelId ? '反馈详情' : '提交反馈' }} <span v-if="panelId">#{{ panelId }}</span></h3>
          <button type="button" aria-label="关闭" :disabled="panelBody?.busy" @click="closePanel">
            <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m5 5 10 10M15 5 5 15"/></svg>
          </button>
        </header>
        <FeedbackThread v-if="panelId" :key="panelId" ref="panelBody" :id="panelId" v-model:draft="replies[panelId]"
          @changed="load(page)" @deleted="deleted" />
        <FeedbackComposer v-else-if="panelId === 0" ref="panelBody" :feedback-types="feedbackTypes"
          :module-options="modules" @published="published" />
      </div>
    </dialog>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import axios from 'axios'
import { createLatestRequest } from '@/utils/latestRequest'
import { loadLocalDraft } from '@/utils/localDraft'
import FeedbackComposer from './feedback/FeedbackComposer.vue'
import FeedbackPager from './feedback/FeedbackPager.vue'
import FeedbackThread from './feedback/FeedbackThread.vue'

defineOptions({ name: 'FeedbackView' })

const feedbackTypes = ref(['Bug反馈', '功能建议', '界面优化', '流程建议', '其他'])
const modules = ref(['巡检系统', '巡检规范库', '检查表原件库', '巡检计划', '巡检排班', '人员档期', '证照管理',
  '考核系统', '车辆管理系统', '数据备份管理', '用户数据管理', '站点数据管理', '检查表数据管理', '巡检规范库数据管理',
  'AI调用统计', '管理系统', '公共功能', '登录与账号', '其他'])
const tabs = [
  { label: '反馈广场', value: 'all', count: 'total' },
  { label: '我提交的', value: 'mine', count: 'mine' },
]
const defaults = { keyword: '', feedback_type: '', module: '', status: '', sort: 'newest' }
const filters = reactive({ scope: 'all', ...defaults })
const expanded = ref(false)
const optionCount = computed(() => [filters.feedback_type, filters.module, filters.status].filter(Boolean).length)
const filtering = computed(() => Boolean(filters.keyword.trim() || optionCount.value))
const sizes = [5, 10, 20, 50]
const sizeKey = 'feedback-page-size:' + (localStorage.getItem('user_id') || 'anonymous')
const preferredSize = Number(localStorage.getItem(sizeKey))
const pageSize = ref(sizes.includes(preferredSize) ? preferredSize : 10)
const page = ref(1)
const pages = ref(1)
const total = ref(0)
const items = ref([])
const summary = ref(null)
const board = ref(null)
const loading = ref(false)
const loadError = ref('')
const retry = ref(null)
const latest = createLatestRequest()
let searchTimer

async function load(nextPage, size = pageSize.value) {
  clearTimeout(searchTimer)
  const request = latest.start()
  loading.value = true
  loadError.value = ''
  try {
    const { data } = await axios.get('/api/feedbacks', {
      params: { ...filters, keyword: filters.keyword.trim(), page: nextPage, page_size: size },
      signal: request.signal,
    })
    if (!request.isCurrent()) return
    if (!data?.success || !data.summary) throw new Error('Missing feedback summary')
    items.value = data.items
    summary.value = data.summary
    total.value = data.total
    pages.value = data.total_pages
    page.value = data.page
    pageSize.value = data.page_size
    feedbackTypes.value = data.options.feedback_types
    modules.value = data.options.modules
    return true
  } catch (err) {
    if (!request.isCurrent()) return
    retry.value = { page: nextPage, size }
    loadError.value = err.response?.data?.error || '暂时无法读取反馈，请稍后重试。'
  } finally {
    if (request.isCurrent()) loading.value = false
  }
}

watch(() => filters.keyword, () => {
  clearTimeout(searchTimer)
  latest.cancel()
  loading.value = true
  searchTimer = setTimeout(() => load(1), 300)
}, { flush: 'sync' })

function setScope(scope) {
  if (scope === filters.scope) return
  filters.scope = scope
  load(1)
}

function resetFilters() {
  Object.assign(filters, defaults)
  load(1)
}

async function changePage(nextPage, size) {
  if (!await load(nextPage, size)) return
  try { localStorage.setItem(sizeKey, String(size)) } catch { /* The preference is optional. */ }
  await nextTick()
  board.value?.closest('.content')?.scrollTo({ top: 0 })
}

const panel = ref(null)
const panelBody = ref(null)
const panelId = ref(null)
const replies = reactive({})
const hasDraft = ref(false)
const notice = ref('')
let noticeTimer
function notify(message) {
  notice.value = message
  clearTimeout(noticeTimer)
  noticeTimer = setTimeout(() => { notice.value = '' }, 3000)
}

function checkDraft() {
  try { hasDraft.value = Boolean(loadLocalDraft('system-feedback')) } catch { hasDraft.value = false }
}

const route = useRoute()
const router = useRouter()

function openNotifiedThread(value) {
  if (typeof value === 'string' && /^[1-9][0-9]{0,9}$/.test(value)) openPanel(Number(value))
}

watch(() => route.query.feedback_id, openNotifiedThread)

async function openPanel(id) {
  panelId.value = id
  await nextTick()
  if (!panel.value?.open) panel.value?.showModal()
}

async function closePanel() {
  if (panelBody.value?.busy) return
  panel.value.close()
  panelId.value = null
  if (route.query.feedback_id) router.replace({ query: { ...route.query, feedback_id: undefined } })
  await nextTick()
  checkDraft()
}

function published(message) {
  closePanel()
  notify(message)
  filters.scope = 'all'
  resetFilters()
  board.value?.closest('.content')?.scrollTo({ top: 0 })
}

function deleted() {
  delete replies[panelId.value]
  closePanel()
  notify('反馈已删除。')
  load(page.value)
}

onMounted(() => {
  checkDraft()
  load(1)
  openNotifiedThread(route.query.feedback_id)
})
onBeforeUnmount(() => {
  clearTimeout(searchTimer)
  clearTimeout(noticeTimer)
  latest.cancel()
})
</script>

<style scoped>
.feedback-page {
  --ink: #132e45;
  --muted: #596f82;
  --line: #dce6ed;
  --teal: #08766e;
  --gutter: clamp(18px, 2vw, 32px);
  container: feedback / inline-size;
  display: flex;
  flex-direction: column;
  gap: 18px;
  width: 100%;
  min-width: 0;
  font-family: "PingFang SC", "Microsoft YaHei", "Noto Sans CJK SC", sans-serif;
  font-size: 14px;
  color: var(--ink);
}
.feedback-page :deep(:is(button, select):not(:disabled)) { cursor: pointer; }
.feedback-page :deep(button:disabled) { opacity: .5; cursor: not-allowed; }
.feedback-page :deep(:is(button, input, select, textarea, [tabindex]):focus-visible) {
  outline: 3px solid #07938560; outline-offset: 1px;
}
.feedback-page :deep(.fb-btn) {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 40px;
  padding: 9px 17px; font-size: 14px; line-height: 1.35; font-weight: 650; white-space: nowrap;
  border-radius: 10px; border: 1px solid var(--line); background: white; color: var(--ink);
  transition: background-color .16s, box-shadow .16s;
}
.feedback-page :deep(.fb-btn:hover:not(:disabled)) { background: #f3f8fa; border-color: #adbfcb; }
.feedback-page :deep(.fb-btn.primary) { background: var(--teal); border-color: var(--teal); color: white; }
.feedback-page :deep(.fb-btn.primary:hover:not(:disabled)) { background: #075e59; }
.feedback-page :deep(.fb-input) {
  width: 100%; min-width: 0; padding: 0 11px; height: 40px; font-size: 14px; font-weight: 450;
  color: var(--ink); background: #fff; border: 1px solid #cfdee7; border-radius: 10px; text-overflow: ellipsis;
}
.feedback-page :deep(.fb-input:is(:hover, :focus)) { border-color: #78b8b1; }
.feedback-page :deep(textarea.fb-input) { height: auto; padding: 10px 12px; line-height: 1.6; resize: vertical; }
.feedback-page :deep(.fb-input::placeholder) { color: #718598; }
.feedback-page :deep(.fb-type), .feedback-page :deep(.fb-status) {
  display: inline-flex; align-items: center; flex: none; gap: 6px; padding: 3px 8px;
  border-radius: 6px; font-size: 12px; font-weight: 600; line-height: 18px; white-space: nowrap;
  color: #50667b; background: #eef3f7;
}
.feedback-page :deep(.fb-type[data-type="Bug反馈"]) { color: #af4329; background: #fff0e9; }
.feedback-page :deep(.fb-type[data-type="功能建议"]) { color: #205ea5; background: #eaf3ff; }
.feedback-page :deep(.fb-type[data-type="界面优化"]) { color: #6846a5; background: #f2edff; }
.feedback-page :deep(.fb-type[data-type="流程建议"]) { color: #935d0f; background: #fff4d6; }
.feedback-page :deep(.fb-status) { padding: 4px 10px; border-radius: 20px; }
.feedback-page :deep(.fb-status::before) { content: ""; width: 6px; height: 6px; background: #889caf; border-radius: 50%; }
.feedback-page :deep(.fb-status.accepted) { color: #08735c; background: #e3f6ee; }
.feedback-page :deep(.fb-status.accepted::before) {
  width: 9px; height: 5px; border-radius: 0; background: none; border: solid currentColor;
  border-width: 0 0 2px 2px; transform: translateY(-1px) rotate(-45deg);
}
svg:not(.illustration) { width: 18px; height: 18px; flex: none; fill: none; stroke: currentColor; stroke-linecap: round; stroke-linejoin: round; stroke-width: 1.8; }
.masthead {
  display: grid; grid-template-columns: 1fr auto; gap: 10px; position: relative; isolation: isolate;
  padding: 23px var(--gutter); overflow: hidden; background: linear-gradient(112deg, #122f49, #165466 60%, #08796f);
  color: white; border-radius: 18px; box-shadow: 0 4px 12px #13384e0c;
}
.illustration { position: absolute; height: 118%; right: 10%; top: -9%; color: #9fe5d8; z-index: -1; }
h2 { margin: 0; font-size: 27px; letter-spacing: .03em; line-height: 1.3; }
.stats, .stats span { display: flex; align-items: baseline; }
.stats { gap: 18px; color: #d5e9ef; font-size: 13px; }
.stats span { gap: 7px; line-height: 1.1; }
.stats span + span { border-left: 1px solid #ffffff38; padding-left: 18px; }
.stats b { font-size: 17px; font-variant-numeric: tabular-nums; color: #fff; }
.masthead .write {
  grid-area: 1 / 2 / 3 / 3; align-self: center; min-height: 43px; padding-inline: 19px;
  border-color: transparent; color: #105d5b; background: #fff; box-shadow: 0 4px 12px #102e4930;
}
.masthead .write:hover:not(:disabled) { background: #e2f9f4; box-shadow: 0 6px 20px #0d273954; }
.board {
  min-width: 0; background: #fff; border: 1px solid var(--line); border-radius: 18px;
  box-shadow: 0 8px 30px #183e5509; scroll-margin-top: 14px;
}
.tools, .tabs, .sorting { display: flex; align-items: center; }
.tools { padding: 0 var(--gutter); justify-content: space-between; gap: 10px; border-bottom: 1px solid var(--line); }
.tools button, .sorting select, .reset { background: none; border: 0; color: var(--muted); }
.tabs { gap: 28px; }
.tabs button {
  display: flex; align-items: center; gap: 8px; height: 62px; padding: 0; position: relative;
  font-size: 16px; font-weight: 650; white-space: nowrap;
}
.tabs small { background: #f0f4f7; padding: 3px 7px; font-size: 12px; border-radius: 6px; }
.tabs button[aria-pressed="true"], .tools button:hover, .reset { color: var(--teal); }
.tabs button[aria-pressed="true"] small { background: #e0f5f0; }
.tabs button[aria-pressed="true"]::after {
  content: ""; position: absolute; bottom: -1px; left: 0; right: 0; height: 3px; background: var(--teal); border-radius: 4px;
}
.sorting { gap: 16px; }
.sorting select { font-size: 14px; min-height: 36px; }
.tools .refresh { display: grid; place-items: center; height: 34px; width: 34px; border: 1px solid var(--line); border-radius: 9px; }
.refresh:disabled svg { animation: spin .9s linear infinite; }
@keyframes spin { to { transform: rotate(360deg); } }
.filters {
  display: grid; grid-template-columns: minmax(230px, 2.3fr) minmax(118px, 1fr) minmax(160px, 1.25fr) minmax(118px, 1fr) auto;
  gap: 12px; padding: 17px var(--gutter); background: linear-gradient(#fff, #f8fbfd); border-bottom: 1px solid var(--line);
}
.search { position: relative; min-width: 0; }
#feedback-options { display: contents; }
.toggle { display: none; }
.search svg { position: absolute; left: 13px; top: 11px; color: #728a9c; pointer-events: none; }
.filters .search input { padding-left: 39px; }
.reset { height: 40px; font-weight: 600; padding: 0 4px; }
.reset:hover { text-decoration: underline; }
.matches { color: var(--muted); font-size: 13px; padding: 14px var(--gutter) 0; }
.matches b { color: var(--teal); }
.rows { transition: opacity .15s; }
.rows.loading { opacity: .65; }
.row {
  width: 100%; display: grid; grid-template-columns: minmax(0,1fr) 80px 92px 18px;
  grid-template-areas: "topic status counts arrow" "excerpt status counts arrow" "meta status counts arrow";
  gap: 7px clamp(12px, 2.6cqw, 42px); align-items: center; padding: 17px var(--gutter);
  text-align: left; color: var(--ink); border: none; background: transparent;
  transition: background-color .14s, box-shadow .14s;
}
.row + .row { border-top: 1px solid #e7eef3; }
.row-topic, .title, .meta, .counts, .counts > span { display: flex; align-items: center; min-width: 0; }
.row-topic { grid-area: topic; gap: 10px; }
.title { gap: 7px; }
.title strong { font-size: 16px; line-height: 1.5; font-weight: 650; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.ai { flex: none; padding: 1px 4px; border: 1px solid #b8dfe9; border-radius: 5px; color: #1c758c; font-size: 10px; font-weight: 700; }
.excerpt { grid-area: excerpt; color: #486176; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; line-height: 1.55; }
.meta { grid-area: meta; color: var(--muted); font-size: 12px; gap: 12px; }
.name { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.meta time, .module { flex: none; }
.module { font-weight: 600; color: #406581; padding-right: 12px; border-right: 1px solid var(--line); }
.row .fb-status { grid-area: status; justify-self: start; }
.counts { grid-area: counts; justify-content: flex-end; gap: 17px; color: var(--muted); font-size: 13px; font-variant-numeric: tabular-nums; }
.counts > span { gap: 5px; }
.counts svg { width: 16px; height: 16px; }
.arrow { grid-area: arrow; color: #7994a7; }
@media (hover: hover) {
  .row:hover { background: #f3fbfa; box-shadow: inset 3px 0 var(--teal); }
  .row:hover .title, .row:hover .arrow { color: var(--teal); }
}
.row:active { background: #eef7f7; }
.empty { min-height: 240px; display: grid; justify-items: center; place-content: center; gap: 16px; color: var(--muted); }
.notice {
  position: fixed; z-index: 1400; bottom: 42px; left: 50%; transform: translateX(-50%);
  max-width: 88vw; width: max-content; padding: 12px 18px; background: #123f49; border-radius: 12px; color: white;
}
dialog {
  padding: 0; border: none; border-radius: 20px; width: min(700px, 94vw); max-width: none; max-height: none;
  color: var(--ink); box-shadow: 0 24px 80px #0f253e3b; overscroll-behavior: contain; overflow: visible;
}
dialog::backdrop { background: #0b223b73; backdrop-filter: blur(4px); }
.panel-inner {
  display: flex; flex-direction: column; max-height: 92vh; max-height: 92dvh; border-radius: inherit;
  background: white; overflow: hidden; --gutter: 24px;
}
.panel-inner header {
  display: flex; align-items: center; justify-content: space-between; flex: none;
  padding: 16px var(--gutter); border-bottom: 1px solid var(--line);
}
.panel-inner h3 { margin: 0; font-size: 19px; }
.panel-inner h3 span { color: var(--muted); font-size: 14px; }
.panel-inner header button { display: grid; place-items: center; width: 34px; height: 34px; color: var(--ink); border: 0; background: #eef4f7; border-radius: 50%; }
.panel-inner header button:hover { background: #dce8ee; }
.panel-inner :deep(.fb-scroll) { overflow: auto; overscroll-behavior: contain; padding: var(--gutter); }
.panel-inner :deep(.fb-footer) {
  display: flex; align-items: center; justify-content: flex-end; gap: 10px; padding: 14px var(--gutter);
  border-top: 1px solid var(--line); background: #f8fafc;
}
.panel-inner :deep(.fb-alert) { padding: 10px var(--gutter); color: #076153; background: #e8f7f4; font-size: 13px; }
.panel-inner :deep(.fb-alert.error) { background: #fff1ee; color: #ad3522; }
@media (max-width: 900px) { .board { scroll-margin-top: 79px; } }
@media (max-width: 600px) {
  dialog { width: 100%; margin: auto 0 0; border-radius: 20px 20px 0 0; }
  .panel-inner { --gutter: 16px; max-height: 94dvh; padding-bottom: env(safe-area-inset-bottom); }
}
@container feedback (max-width: 860px) {
  .filters { grid-template-columns: 1fr 1.35fr 1fr auto; gap: 10px; }
  .search { grid-column: 1/-1; }
  .row {
    grid-template-columns: minmax(0,1fr) auto; grid-template-areas: "topic status" "excerpt excerpt" "meta counts";
  }
  .arrow { display: none; }
  .illustration { right: 5%; opacity: .55; }
}
@container feedback (max-width: 620px) {
  .masthead, .board { --gutter: 14px; border-radius: 15px; }
  .masthead { padding-block: 15px; align-items: center; gap: 15px 6px; }
  .illustration { right: 0; transform: translateX(18%); opacity: .12; }
  .masthead h2 { font-size: 22px; }
  .masthead .write { grid-area: 1 / 2; font-size: 14px; min-height: 38px; padding: 8px 12px; }
  .stats { grid-column: 1 / -1; font-size: 12px; gap: 12px; }
  .stats span + span { padding-left: 12px; }
  .stats b { font-size: 15px; }
  .tabs { gap: 15px; }
  .tabs button { height: 52px; font-size: 14px; gap: 5px; }
  .tabs small { font-size: 11px; padding: 2px 5px; }
  .sorting { gap: 4px; }
  .tools .refresh { width: 32px; height: 32px; }
  .filters { padding-block: 12px; grid-template-columns: minmax(0,1fr) auto; gap: 8px; }
  .search { grid-column: auto; }
  #feedback-options { display: none; }
  #feedback-options.expanded {
    display: grid; grid-column: 1 / -1; grid-template-columns: repeat(2, minmax(0,1fr)); gap: 8px;
  }
  .filters .fb-input, .reset, .toggle { height: 40px; font-size: 14px; }
  .toggle { display: flex; align-items: center; justify-content: center; gap: 4px; padding: 0 10px; background: #fff; border: 1px solid var(--line); color: var(--ink); border-radius: 10px; }
  .toggle.active, .reset { border: 1px solid #cbe3e1; border-radius: 10px; background: #eef8f6; color: var(--teal); }
  .search input::placeholder { font-size: 13px; }
  .row {
    grid-template-columns: auto minmax(0,1fr) auto; align-items: center;
    grid-template-areas: "type module status" "title title title" "excerpt excerpt excerpt" "name time counts";
    padding-block: 16px; gap: 8px;
  }
  .row-topic, .meta { display: contents; }
  .row-topic .fb-type { grid-area: type; justify-self: start; }
  .module { grid-area: module; font-size: 12px; padding: 0; border: none; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
  .row .fb-status { justify-self: end; font-size: 11px; padding: 2px 8px; }
  .title { grid-area: title; align-items: baseline; }
  .title strong, .excerpt {
    display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; white-space: normal; overflow-wrap: anywhere;
  }
  .excerpt { font-size: 13px; }
  .name { grid-area: name; max-width: 23cqw; }
  .meta time { grid-area: time; white-space: nowrap; }
  .counts { font-size: 12px; gap: 10px; }
  .counts span { gap: 3px; }
}
@container feedback (max-width: 365px) {
  .tools, .tabs { gap: 8px; }
  .tabs small { display: none; }
  .row { column-gap: 6px; }
  .counts { gap: 6px; }
  .name { max-width: 19cqw; }
}
@media (prefers-reduced-motion: reduce) {
  .rows, .row { transition: none; }
  .refresh:disabled svg { animation: none; }
}
</style>
