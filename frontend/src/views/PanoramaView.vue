<script setup>
import { provide, ref, onMounted, computed, watch } from 'vue'
import { workspace, period, states } from './panorama/workspace'
import ProfileBoard from './panorama/ProfileBoard.vue'
import TraceDrawer from './panorama/TraceDrawer.vue'
import ProfileStudio from './panorama/ProfileStudio.vue'
import './panorama/panorama.css'
const w = workspace()
provide('panorama', w)
const mode = ref('单月'),
  begin = ref(w.initial),
  end = ref(w.initial),
  multi = ref([]),
  picker = ref(false)
const p = computed(() => w.plan)
const version = computed(() => (w.report?.id ? 'V' + w.report.id : w.report ? '草稿预览' : '未生成'))
const checks = computed(() => Object.values(p.value?.diffs || {}))
function choose(list) {
  if (!list.length) {
    w.error = '请选择有效的月份或起止区间'
    return
  }
  picker.value = false
  w.check(list)
}
function quick(n) {
  const d = new Date(w.initial + '-01T00:00:00Z')
  d.setUTCMonth(d.getUTCMonth() - n)
  choose(
    n === 1
      ? [d.toISOString().slice(0, 7)]
      : period(n ? d.toISOString().slice(0, 7) : w.initial.slice(0, 4) + '-01', w.initial),
  )
}
function pick() {
  begin.value = w.months[0] || w.initial
  end.value = w.months.at(-1) || begin.value
  mode.value = w.months.length > 1 ? '多选' : '单月'
  multi.value = w.months.slice()
  picker.value = true
}
function toggle(m) {
  if (m) multi.value = multi.value.includes(m) ? multi.value.filter((x) => x !== m) : [...multi.value, m].sort()
}
function escape() {
  if (w.editor) w.editor = null
  else if (w.drawer) w.drawer = null
  else if (picker.value) picker.value = false
  else w.theater = false
}
onMounted(w.init)
watch(
  () => w.message,
  (x) => {
    if (x)
      setTimeout(() => {
        if (w.message === x) w.message = ''
      }, 4800)
  },
)
</script>
<template>
  <main class="pano" :class="{ projection: w.theater }" @keydown.esc="escape">
    <header class="pa-head">
      <div>
        <small>智能运营系统 / STATION INTELLIGENCE</small>
        <h1>
          全景画像 <em>{{ version }}</em>
        </h1>
      </div>
      <button class="pa-month" @click="pick">{{ w.months.join(' · ') || '选择统计月份' }} ▾</button>
      <div class="pa-actions">
        <button @click="w.check()" :disabled="!!w.loading">核对更新</button>
        <button v-if="w.can('export') && w.report?.id" @click="w.download">离线导出</button>
        <button v-if="w.tab === 0 && w.view" @click="w.theater = !w.theater">
          {{ w.theater ? '退出演示' : '大屏演示' }}
        </button>
        <button v-if="p && w.can('generate') && !w.theater" class="pa-main" @click="w.tab = 5">生成与历史</button>
      </div>
      <div class="pa-status">
        <b v-if="w.loading">正在核对数据…</b>
        <b v-else-if="w.job">V{{ w.job.id }} 生成中 · 已请求 {{ w.job.progress.calls || 0 }} 次
          <template v-if="w.job.progress.done"> · 已处理 {{w.job.progress.done}} / {{w.job.progress.total}} 项</template></b>
        <b v-else-if="w.report"
          >{{ w.live ? (w.report.id ? '匹配最新输入' : '预览 · 未发布') : '历史版本 · 非最新' }} · 待确认
          {{ w.report.progress.pending || 0 }}
          <template v-for="(count,label) in w.report.progress.pendingByStage" :key="label"> · {{label}} {{count}}</template></b
        >
        <span v-if="w.report">数据截至 {{ w.report.at.slice(0, 16).replace('T', ' ') }} · 按检查月归属</span>
        <span v-if="p"
          >复用 {{ checks.filter((x) => x.reuse).length }} / {{ checks.length }} 个月 · 待 AI
          {{ p.progress.remaining || 0 }} 项</span
        >
        <span v-for="(v, k) in w.filters" :key="k" v-show="v">{{
          k === 'station'
            ? w.view?.stations.find((x) => x.id == v)?.name
            : k === 'table'
              ? w.report?.tables?.[v]?.name
              : v
        }}</span>
      </div>
    </header>
    <div
      v-if="w.error || w.message"
      class="pa-alert"
      :class="{ bad: w.error }"
      role="alert"
      @click="w.error = w.message = ''"
    >
      {{ w.error || w.message }} ×
    </div>
    <nav v-if="!w.theater" class="pa-nav">
      <template v-for="(t, i) in w.tabs" :key="t">
        <button
          v-if="![1, 2, 3].includes(i) || w.can('detail')"
          :class="{ active: i === w.tab }"
          @click="w.tab = i"
        >
          {{ t }}
        </button>
      </template>
    </nav>
    <section v-if="p && (!w.report?.id || w.tab === 5 || !w.live) && !w.theater" class="pa-card">
      <div class="pa-row">
        <strong>{{ w.job ? '正在生成' : p.hit ? '已有匹配版本 V' + p.hit.id : '生成计划' }}</strong>
        <span v-if="p.hit">直接打开成稿 · 本次新增请求 0 次</span>
        <span v-else
          >归因 / 配对：新增 {{ (p.progress.stages?.cause?.new || 0) + (p.progress.stages?.pair?.new || 0) }} ·
          命中 {{ (p.progress.stages?.cause?.reuse || 0) + (p.progress.stages?.pair?.reuse || 0) }} ·
          选月、预览不调用 AI</span
        >
      </div>
      <p v-if="p.last">
        上次成稿 V{{ p.last.id }} · {{ p.last.created_at.slice(0, 16) }}
        {{ !p.hit ? '· 当前输入、规则或草稿已变更' : '' }}
      </p>
      <div class="pa-months">
        <article v-for="(x, m) in p.diffs" :key="m">
          <b>{{ m }}</b> {{ !x.count ? '无可用记录' : x.reuse ? '复用 V' + x.origin : '待更新' }} ·
          {{ x.count }} 条
          <small>新增 {{ x.added }} / 移除 {{ x.removed }} / 修改 {{ x.modified }}</small>
        </article>
      </div>
      <div class="pa-actions" v-if="!w.job">
        <button v-if="p.hit" @click="w.load(p.hit.id)">打开匹配版</button>
        <button @click="w.load(null)">预览重算 · 免费</button>
        <button v-if="w.can('generate')" class="pa-main" :disabled="!!w.loading" @click="w.generate()">
          仅规则计算 · 生成 / 更新画像
        </button>
        <button
          v-if="w.can('generate') && w.can('ai') && w.can('detail') && p.progress.remaining"
          class="pa-gold"
          :disabled="!!w.loading"
          @click="w.generate(true)"
        >
          补齐 AI {{ p.progress.remaining }} 项 · 可能计费
        </button>
      </div>
    </section>
    <ProfileBoard v-if="w.view && w.tab === 0" />
    <ProfileStudio v-else-if="w.tab === 5 || w.report" />
    <div v-else-if="!w.loading && !w.error" class="pa-empty">
      选择月份后，点击「预览重算」查看规则结果，或从生成与历史打开成稿。
    </div>
    <Teleport to="body">
      <div class="pano pa-mask" v-if="picker" @click.self="picker = false" @keydown.esc="picker = false">
        <section class="pa-modal">
          <div class="pa-row">
            <h2>选择统计月份</h2>
            <button @click="picker = false">关闭</button>
          </div>
          <div class="pa-actions">
            <button
              v-for="x in ['单月', '区间', '多选']"
              :key="x"
              :class="{ 'pa-main': mode === x }"
              @click="mode = x"
            >
              {{ x }}
            </button>
          </div>
          <div class="pa-actions">
            <input type="month" v-model="begin" /><input v-if="mode === '区间'" type="month" v-model="end" />
            <button v-if="mode === '多选'" @click="toggle(begin)">增减此月</button>
          </div>
          <div class="pa-months">
            <button
              v-for="m in [...new Set([...(w.info.months || []), ...Object.keys(w.info.versions || {}), ...multi])]
                .sort()
                .reverse()"
              :key="m"
              :class="{ 'pa-main': mode === '多选' ? multi.includes(m) : m === begin }"
              @click="mode === '多选' ? toggle(m) : (begin = m)"
            >
              {{ m }}<small v-if="w.info.versions?.[m]">已有月基础</small>
            </button>
          </div>
          <div class="pa-actions">
            <button @click="quick(1)">上月</button><button @click="quick(2)">近三个月</button
            ><button @click="quick(0)">本年</button>
            <button
              class="pa-main"
              @click="choose(mode === '单月' ? [begin] : mode === '区间' ? period(begin, end) : multi)"
            >
              检查选期
            </button>
          </div>
        </section>
      </div>
      <TraceDrawer v-if="w.drawer || w.editor" />
    </Teleport>
  </main>
</template>
