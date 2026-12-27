<template>
  <button class="history-trigger" type="button" aria-haspopup="dialog" @click="open">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l3 2" /></svg>
    查看版本历史
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="release-dialog" aria-labelledby="release-title" @click.self="dialog.close()" @close="visible = false">
      <div v-if="visible" class="release-shell">
        <header>
          <div>
            <h2 id="release-title">版本历史 <span>当前 v{{ appVersion }}</span></h2>
            <p>自 {{ versionHistory.at(-1).date }} 上线</p>
          </div>
          <div class="total">累计更新 <strong>{{ versionHistory.length }}</strong> 次</div>
          <button type="button" class="close" aria-label="关闭版本历史" @click="dialog.close()" autofocus>
            <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m6 6 12 12M6 18 18 6" /></svg>
          </button>
        </header>
        <div class="body">
          <nav aria-label="按月份查看">
            <h3>发布时间</h3>
            <button type="button" :aria-pressed="!month" @click="month = ''">全部月份 <b>{{ versionHistory.length }}</b></button>
            <button v-for="m in months" :key="m.key" type="button" :aria-pressed="month === m.key" @click="month = m.key">
              <span>{{ m.label }}</span>
              <i aria-hidden="true"><i :style="{ width: m.count / maxCount * 100 + '%' }"></i></i>
              <b>{{ m.count }}</b>
            </button>
          </nav>
          <div class="release-content">
            <div class="tools">
              <select v-model="month" aria-label="发布时间">
                <option value="">全部月份</option>
                <option v-for="m in months" :key="m.key" :value="m.key">{{ m.label }} ({{ m.count }})</option>
              </select>
              <label>
                <svg viewBox="0 0 24 24" aria-hidden="true"><circle cx="10.5" cy="10.5" r="7" /><path d="m16 16 5 5" /></svg>
                <input v-model.trim="query" type="search" aria-label="搜索版本历史" placeholder="搜索版本号或更新内容" />
              </label>
            </div>
            <div class="timeline" ref="timeline" tabindex="0" aria-label="版本记录">
              <article v-for="entry in entries" :key="entry.version" :class="{ latest: entry.version === 'v' + appVersion }">
                <div class="meta">
                  <b>{{ entry.version }}</b>
                  <time :datetime="entry.date">{{ entry.date }}</time>
                  <span v-if="entry.version === 'v' + appVersion">最新发布</span>
                </div>
                <h3>{{ entry.title }}</h3>
                <p>{{ entry.summary }}</p>
                <details v-if="entry.items?.length">
                  <summary>{{ entry.items.length }} 项更新明细</summary>
                  <ul><li v-for="item in entry.items" :key="item">{{ item }}</li></ul>
                </details>
              </article>
              <div v-if="!entries.length" class="empty">
                <h3>未找到匹配的版本</h3>
                <button type="button" @click="reset">查看全部版本</button>
              </div>
            </div>
            <footer>
              <span aria-live="polite">{{ query || month ? '匹配' : '共' }} {{ matches.length }} 条记录</span>
              <div v-if="pages > 1">
                <button type="button" :disabled="page === 1" @click="page--">上一页</button>
                <span>{{ page }} / {{ pages }}</span>
                <button type="button" :disabled="page === pages" @click="page++">下一页</button>
              </div>
            </footer>
          </div>
        </div>
      </div>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { appVersion, versionHistory } from '@/config/versionInfo'

const dialog = ref(null)
const timeline = ref(null)
const visible = ref(false)
const month = ref('')
const query = ref('')
const page = ref(1)
const pageSize = 10
const months = computed(() => {
  const counts = new Map()
  for (const entry of versionHistory) {
    const key = entry.date.slice(0, 7)
    counts.set(key, (counts.get(key) || 0) + 1)
  }
  return Array.from(counts, ([key, count]) => ({ key, count, label: key.replace('-', '年') + '月' }))
})
const maxCount = computed(() => Math.max(...months.value.map(m => m.count)))
const matches = computed(() => {
  const needle = query.value.toLowerCase()
  return versionHistory.filter(entry => entry.date.startsWith(month.value) && (!needle ||
    [entry.version, entry.date, entry.title, entry.summary, ...(entry.items || [])]
      .some(text => text.toLowerCase().includes(needle))))
})
const pages = computed(() => Math.ceil(matches.value.length / pageSize))
const entries = computed(() => matches.value.slice((page.value - 1) * pageSize, page.value * pageSize))

watch([month, query], () => { page.value = 1 })
watch(entries, () => timeline.value?.scrollTo(0, 0), { flush: 'post' })

function reset() {
  page.value = 1
  month.value = query.value = ''
}
async function open() {
  reset()
  visible.value = true
  await nextTick()
  dialog.value?.showModal()
}
</script>

<style scoped>
.history-trigger, button, select, input { font: inherit; color: inherit; }
button { border: 0; background: transparent; cursor: pointer; }
button:focus-visible, select:focus-visible, .timeline:focus-visible { outline: 2px solid #4095ef; outline-offset: -2px; }
svg { width: 18px; height: 18px; flex: none; fill: none; stroke: currentColor; stroke-width: 1.9; stroke-linecap: round; stroke-linejoin: round; }
.history-trigger {
  display: inline-flex; align-items: center; gap: 7px; min-height: 34px; padding: 0 13px;
  border: 1px solid #93c5fd59; background: #ffffff12; border-radius: 10px;
  color: #e1f2ff; font-size: 13px; font-weight: 700;
}
.history-trigger:hover, .close:hover { background: #ffffff28; }
:global(body:has(.release-dialog[open])) { overflow: hidden; }
.release-dialog {
  padding: 0; margin: auto; width: min(950px, 94vw); max-width: none; max-height: none;
  border: 0; border-radius: 22px; color: #142940; box-shadow: 0 26px 110px #07142d59;
  font: 14px/1.55 'PingFang SC', 'Microsoft YaHei', sans-serif;
  font-variant-numeric: tabular-nums; --line: #dfe8f1; --blue: #1a57c3;
}
.release-dialog::backdrop { background: #08183199; backdrop-filter: blur(6px); }
.release-shell { display: flex; flex-direction: column; height: min(780px, 88vh); height: min(780px, 88dvh); }
header, .total, .tools, .meta, footer, footer div, h2, label, nav button { display: flex; align-items: center; }
h2, h3, p { margin: 0; }
header {
  position: relative; padding: 26px 80px 26px 32px; justify-content: space-between;
  color: white; background: radial-gradient(ellipse at 90% -25%, #207781, transparent 68%), linear-gradient(110deg, #0d244a, #153c61);
}
header::before {
  content: ''; position: absolute; inset: 0; pointer-events: none;
  background-image: linear-gradient(to right, #ffffff0c 1px, transparent 1px), linear-gradient(#ffffff0c 1px, transparent 1px);
  background-size: 28px 28px; mask-image: linear-gradient(90deg,transparent,#000);
}
h2 { font-size: 25px; gap: 12px; }
h2 span { letter-spacing: 0; padding: 3px 9px; border: 1px solid #89e6ee51; border-radius: 7px; background: #3bd9ea17; color: #a3f3ed; font-size: 12px; }
header p { margin-top: 5px; color: #bdcfe3; font-size: 13px; }
.total { align-items: baseline; gap: 8px; color: #d3e9f5; font-weight: 600; }
.total strong { color: #fff; font-size: 42px; letter-spacing: -1px; line-height: 1; }
.close { position: absolute; top: 20px; right: 20px; width: 34px; height: 34px; display: grid; place-items: center; border-radius: 50%; background: #ffffff17; }
.body { display: grid; grid-template-columns: 224px minmax(0,1fr); flex: 1; min-height: 0; grid-template-rows: minmax(0,1fr); }
nav { padding: 20px 14px; background: #f5f8fc; border-right: 1px solid var(--line); overflow-y: auto; }
nav h3 { font-size: 13px; margin: 0 12px 12px; color: #65768d; }
nav button { width: 100%; padding: 11px; margin-bottom: 4px; gap: 9px; border-radius: 9px; color: #405873; font-size: 13px; }
nav b { margin-left: auto; text-align: right; min-width: 21px; }
nav i { display: block; height: 5px; flex: 1; border-radius: 5px; background: #e3eaf4; }
nav i i { background: #94b6d8; }
nav button:hover { background: #e9eff9; }
nav button[aria-pressed=true] { background: #dfeaff; color: var(--blue); font-weight: 700; }
nav button[aria-pressed=true] i i { background: var(--blue); }
.release-content { display: flex; flex-direction: column; min-width: 0; }
.tools { gap: 8px; padding: 18px 28px 14px; }
label, select { min-width: 0; border: 1px solid #d4e0ed; border-radius: 10px; background: #f9fbfd; height: 40px; padding: 0 12px; }
label { flex: 1; gap: 9px; color: #627894; }
label:focus-within { border-color: #5799ed; box-shadow: 0 0 0 3px #e5f1ff; }
input { outline: none; border: 0; background: none; width: 100%; min-width: 0; color: #172b43; }
select { display: none; }
.timeline { overflow: auto; overscroll-behavior: contain; flex: 1; padding: 2px 28px 0 43px; }
article { position: relative; padding: 0 0 22px 23px; border-left: 1px solid #d7e1ed; }
article::before { content: ''; position: absolute; width: 9px; height: 9px; top: 8px; left: -5px; border-radius: 50%; background: #97afc9; box-shadow: 0 0 0 4px white; }
article.latest::before { background: #078477; box-shadow: 0 0 0 4px #d6f4ed; }
article:last-child { border-color: transparent; }
.meta { gap: 12px; color: #64768b; font-size: 13px; }
.meta b { color: var(--blue); background: #eaf1ff; padding: 2px 8px; border-radius: 6px; }
.latest .meta b { color: white; background: #087e72; }
.meta span { font-size: 12px; color: #087768; font-weight: 700; }
article h3 { margin: 7px 0 4px; font-size: 16px; }
article p, ul { color: #50627a; line-height: 1.8; overflow-wrap: anywhere; }
details { margin-top: 8px; }
summary { color: var(--blue); font-size: 13px; cursor: pointer; width: fit-content; }
ul { margin: 6px 0 0; padding: 10px 16px 10px 28px; border-radius: 10px; background: #f6f9fd; }
.empty { text-align: center; padding: 44px 0; }
.empty button { color: var(--blue); padding: 10px; }
footer { padding: 14px 28px; border-top: 1px solid var(--line); justify-content: space-between; font-size: 13px; color: #526a86; }
footer div { gap: 12px; }
footer button { padding: 6px 12px; border-radius: 9px; color: var(--blue); border: 1px solid #c7d9f6; }
footer button:disabled { color: #8796a9; border-color: var(--line); cursor: not-allowed; }
footer button:hover:not(:disabled) { background: #edf5ff; }
@media (max-width: 720px) {
  .release-dialog { width: calc(100vw - 20px); border-radius: 17px; }
  .release-shell { height: 92dvh; }
  .body { display: flex; }
  .release-content { width: 100%; }
  header { display: block; padding: 15px 16px; }
  h2 { font-size: 20px; }
  header p { display: none; }
  .close { top: 12px; right: 12px; }
  .total { font-size: 13px; margin-top: 8px; }
  .total strong { font-size: 26px; }
  nav { display: none; }
  .tools { padding: 12px; }
  select { display: block; max-width: 38%; padding: 0 4px; font-size: 13px; }
  label { padding: 0 8px; gap: 4px; }
  input { font-size: 16px; }
  input::placeholder { font-size: 13px; }
  .timeline { padding: 4px 14px 0 21px; }
  article { padding: 0 0 16px 16px; }
  article h3 { font-size: 15px; }
  footer { padding: 10px 12px; font-size: 12px; }
  footer div { gap: 6px; }
  footer button { padding: 9px 7px; }
}
</style>
