<template>
  <button type="button" class="plan-trigger calendar-trigger" @click="open">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
      <rect x="3" y="5" width="18" height="16" rx="3" />
      <path d="M7 2v6m10-6v6M3 11h18m-13 5h3m2 0h3" />
    </svg>
    工作日历
  </button>
  <Teleport to="body">
    <dialog ref="panel" aria-labelledby="calendar-label" :aria-busy="!!busy">
      <header>
        <div>
          <h3 id="calendar-label">工作日历</h3>
          <p>人员档期与巡检排班共用，含法定节假日及调休补班。</p>
        </div>
        <button type="button" aria-label="关闭工作日历" @click="panel.close()">×</button>
      </header>
      <main v-if="data">
        <div class="section-heading">
          <strong>年度覆盖</strong>
          <small>{{ data.checked_at ? (data.manual ? '手动' : '自动') + '检查 · ' + data.checked_at : '尚未同步' }}</small>
        </div>
        <div class="years">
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
        </div>
        <div class="settings">
          <label>
            <input v-model="enabled" type="checkbox" role="switch" :disabled="!!busy || !data.can_edit" />
            每日自动同步
          </label>
          <label>北京时间
            <input type="time" v-model="runAt" :disabled="!!busy || !enabled || !data.can_edit" />
          </label>
        </div>
        <p>通过 holiday-cn 获取国务院公布的放假安排，每次核对当年和下一年。新年度数据未发布或校验失败时保留原日历，不推算缺失日期。</p>
        <p v-if="!data.can_edit">仅可查看，更新和设置需要巡检排班编辑权限。</p>
      </main>
      <p v-if="error || notice || busy" class="notice" :class="{ warning: error }" role="status">
        {{ error || busy || notice }}
      </p>
      <footer v-if="data?.can_edit || (!data && error)">
        <button v-if="!data" type="button" @click="send('get')">重新读取</button>
        <template v-else>
          <button type="button" :disabled="!!busy || !dirty || !runAt" @click="send('put')">保存设置</button>
          <button class="primary" type="button" :disabled="!!busy" @click="send('post')">
            {{ busy === syncing ? '更新中…' : '立即更新' }}
          </button>
        </template>
      </footer>
    </dialog>
  </Teleport>
</template>

<script setup>
import axios from 'axios'
import { computed, ref } from 'vue'

const panel = ref(null)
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
function open() {
  panel.value.showModal()
  if (!busy.value) {
    data.value = null
    send('get')
  }
}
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
.calendar-trigger, button, label { display: inline-flex; align-items: center; gap: 7px; }
button { cursor: pointer; border: 1px solid #cfdeea; font: inherit; font-weight: 600; background: #fff; color: #274a62; border-radius: 9px; padding: 10px 15px; white-space: nowrap; }
button:disabled { opacity: .5; cursor: not-allowed; }
dialog { width: min(540px, 94vw); max-height: 90dvh; padding: 0; border: 0; border-radius: 20px; box-shadow: 0 20px 70px #0b263d38; color: #18364e; font-size: 14px; }
dialog::backdrop { background: #0c26496b; backdrop-filter: blur(3px); }
header, footer, .section-heading, .settings { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; }
header { background: linear-gradient(115deg,#102e4c,#21607a); padding: 21px; color: white; flex-wrap: nowrap; }
h3 { margin: 0; font-size: 21px; }
p, small { font-size: 12px; color: #56718a; line-height: 1.7; margin: 6px 0 0; }
header p { color: #cce4ed; }
header button { font-size: 22px; background: #ffffff16; color: white; border-color: #ffffff40; padding: 2px 10px; }
main { padding: 20px; }
.years { display: grid; grid-template-columns: repeat(auto-fit,minmax(min(208px,100%),1fr)); gap: 10px; margin-top: 12px; }
article { background: #f0faf7; border: 1px solid #cbe8e1; border-radius: 12px; padding: 13px; }
article span, .notice { color: #087566; font-size: 12px; }
.incomplete { background: #fff9ef; border-color: #f2dfb9; }
.incomplete span, .warning { color: #a44f0b; }
.settings { margin: 18px 0 10px; padding-top: 16px; border-top: 1px solid #dbe7ef; }
label { font-weight: 600; font-size: 13px; }
input[type=checkbox] { width: 18px; height: 18px; margin: 0; accent-color: #107b72; }
input[type=time] { padding: 7px; background: white; border: 1px solid #cadbe7; border-radius: 8px; color: inherit; }
.notice { margin: 0; padding: 12px 20px; background: #f6fafc; }
footer { padding: 14px 20px; border-top: 1px solid #dce6ee; justify-content: flex-end; }
.primary { background: #176b74; border-color: #176b74; color: white; }
</style>
