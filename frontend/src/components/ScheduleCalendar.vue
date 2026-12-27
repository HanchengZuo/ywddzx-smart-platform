<template>
  <section class="calendar" aria-labelledby="calendar-label" :aria-busy="!!busy">
    <header>
      <div>
        <h3 id="calendar-label">工作日历</h3>
        <p>人员档期与巡检排班共用。每次核对当年和下一年的节假日及调休补班安排。</p>
      </div>
      <label v-if="data" class="toggle">
        <input v-model="enabled" type="checkbox" role="switch" :disabled="!!busy" />
        每日自动同步
      </label>
    </header>
    <div v-if="data" class="years">
      <article v-for="year in data.years" :key="year.year" :class="{ incomplete: year.days !== year.expected }">
        <div class="section-heading">
          <b>{{ year.year }} 年</b>
          <span>{{ year.days === year.expected ? '全年已覆盖' : '缺 ' + (year.expected - year.days) + ' 天' }}</span>
        </div>
        <p v-if="year.days === year.expected">工作日 <b>{{ year.working }}</b> 天，含补班 {{ year.makeup }} 天</p>
        <p v-else>已收录 {{ year.days }} / {{ year.expected }} 天</p>
        <small v-if="data.results[year.year]" :class="{ warning: data.results[year.year].state !== 'ok' }">
          {{ resultLabel(data.results[year.year]) }}
        </small>
      </article>
      <div class="settings">
        <label>同步时间（北京时间）
          <input type="time" v-model="runAt" :disabled="!!busy || !enabled" />
        </label>
        <small>{{ data.checked_at ? (data.manual ? '上次手动检查：' : '上次自动检查：') + data.checked_at : '尚未同步' }}</small>
      </div>
    </div>
    <footer>
      <div role="status" :class="{ warning: error }">
        {{ error || busy || (dirty ? '有未保存的修改' : notice) || '通过 holiday-cn 同步，数据未发布或校验失败时保留原日历。' }}
      </div>
      <button v-if="!data && error" type="button" @click="send('get')">重新读取</button>
      <div v-if="data" class="actions">
        <button type="button" :disabled="!!busy" @click="send('post')">
          {{ busy === syncing ? '更新中…' : '立即更新' }}
        </button>
        <button class="primary" type="button" :disabled="!!busy || !dirty || !runAt" @click="send('put')">保存设置</button>
      </div>
    </footer>
  </section>
</template>

<script setup>
import axios from 'axios'
import { computed, onMounted, ref } from 'vue'

const data = ref(null)
const busy = ref('')
const syncing = '正在核对节假日及调休安排…'
const error = ref('')
const notice = ref('')
const enabled = ref(true)
const runAt = ref('02:00')
const dirty = computed(() => data.value &&
  (runAt.value !== data.value.run_at || enabled.value !== data.value.enabled))

function resultLabel(result) {
  if (result.state === 'ok') return result.changed ? '已更新 ' + result.changed + ' 天' : '无需更新'
  return { missing: '数据源暂无该年度安排', offline: '联网失败，原日历不变', invalid: '数据未通过校验，未写入' }[result.state]
}
onMounted(() => send('get'))
async function send(method) {
  if (busy.value) return
  error.value = notice.value = ''
  busy.value = { get: '正在读取日历…', put: '正在保存设置…', post: syncing }[method]
  try {
    const { data: next } = await axios({
      url: '/api/inspection-schedule/calendar', method, timeout: 45000,
      data: method === 'put' ? { enabled: enabled.value, run_at: runAt.value } : undefined,
    })
    if (method !== 'post' || !dirty.value) {
      enabled.value = next.enabled
      runAt.value = next.run_at
    }
    data.value = next
    if (method === 'put') notice.value = '自动同步设置已保存。'
    if (method === 'post') {
      const results = Object.values(next.results)
      if (results.some(r => r.changed)) window.dispatchEvent(new Event('inspection-schedule-changed'))
      if (results.some(r => ['offline', 'invalid'].includes(r.state))) {
        error.value = '部分年度未能同步，请查看年度结果后重试。'
      } else {
        notice.value = '已检查年度日历，更新 ' + results.reduce((sum, r) => sum + r.changed, 0) + ' 天。'
      }
    }
  } catch (err) {
    error.value = err.response?.data?.error || '工作日历请求失败，请稍后重试。'
  } finally {
    busy.value = ''
  }
}
</script>

<style scoped>
.calendar { padding: 18px; border: 1px solid var(--line); border-radius: 12px; background: white; }
header, footer, .section-heading, label, .actions { display: flex; align-items: center; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
h3 { margin: 0; font-size: 18px; }
p, small { display: block; color: var(--muted); margin: 5px 0 0; font-size: 13px; line-height: 1.65; }
small { font-size: 12px; }
label { font-size: 14px; font-weight: 650; }
.toggle { cursor: pointer; }
input[role=switch] { appearance: none; margin: 0; width: 42px; height: 24px; border-radius: 20px; padding: 3px; background: #64788a; cursor: pointer; }
input[role=switch]::before { content: ''; display: block; width: 18px; height: 18px; border-radius: 50%; background: white; transition: transform .16s ease; }
input:checked { background: var(--accent); }
input:checked::before { transform: translateX(18px); }
input[type=time] { padding: 7px; background: white; border: 1px solid var(--line); border-radius: 8px; color: inherit; }
.years { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(255px,100%),1fr)); gap: 10px; margin: 14px 0; }
article, .settings { background: #f0f8f7; border: 1px solid #cbe8e1; border-radius: 10px; padding: 13px; }
article span { color: var(--accent); font-size: 12px; }
.incomplete { background: #fff9ef; border-color: #f2dfb9; }
.incomplete span, .warning { color: #a44f0b; }
.settings { background: #f8fbfc; border-color: var(--line); }
footer { padding-top: 12px; border-top: 1px solid var(--line); font-size: 13px; }
button { min-height: 36px; padding: 5px 12px; border: 1px solid var(--line); border-radius: 8px; color: var(--ink); background: white; font: inherit; font-weight: 650; cursor: pointer; }
button:disabled, input:disabled { opacity: .55; cursor: not-allowed; }
.primary { background: var(--accent); border-color: var(--accent); color: white; }
@media (max-width: 680px) { .calendar { padding: 14px; } }
</style>
