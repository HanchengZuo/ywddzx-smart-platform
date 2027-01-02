<template>
  <div class="timing">
    <div class="metrics">
      <div class="primary">
        <span>{{ !terminal ? '当前环节已停留' : closed ? '登记至闭环总耗时' : '登记至处理结束' }}</span>
        <strong>{{ elapsedText(terminal ? total : current) }}</strong>
        <small v-if="!terminal && clock.current_since_ms">自 {{ stamp(clock.current_since_ms) }}</small>
        <small v-else-if="terminal && clock.end_ms">{{ stamp(clock.end_ms) }} 结束</small>
      </div>
      <div>
        <span>{{ terminal ? '登记时间' : '登记至今' }}</span>
        <strong v-if="!terminal">{{ elapsedText(total) }}</strong>
        <strong v-else class="date">{{ stamp(clock.start_ms) }}</strong>
        <small v-if="!terminal">{{ stamp(clock.start_ms) }} 登记</small>
      </div>
    </div>
    <details :open="!compact">
      <summary>各环节耗时 <small>自然时间 · 含非工作日</small></summary>
      <div v-for="(row, i) in rows" :key="i" class="segment" :class="{ active: row.active }"
        :title="stamp(row.start_ms) + ' 至 ' + (row.active ? '当前' : stamp(row.end_ms))">
        <span>{{ row.label }}<small v-if="row.round">第{{ row.round }}轮</small></span>
        <span class="rail" aria-hidden="true">
          <i v-if="row.duration != null" :style="{ width: (100 * row.duration / maxDuration) + '%' }" />
        </span>
        <b>{{ elapsedText(row.duration) }}</b>
      </div>
      <small v-if="total == null || (!terminal && current == null)">缺少可核实的流转时间，仅展示有记录的耗时。</small>
    </details>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { elapsedRows, elapsedText, progressView } from '@/utils/issueProgress'

const props = defineProps({ progress: { type: Object, required: true }, compact: Boolean })
const clock = computed(() => props.progress.timing)
const terminal = computed(() => progressView(props.progress).terminal)
const closed = computed(() => props.progress.stage === 'closed')
const now = ref(0)
watch(clock, (value, _, onCleanup) => {
  now.value = value.now_ms
  if (terminal.value) return
  const offset = value.now_ms - Date.now()
  const timer = setInterval(() => { now.value = Date.now() + offset }, 1000)
  onCleanup(() => clearInterval(timer))
}, { immediate: true })
const total = computed(() => {
  const end = terminal.value ? clock.value.end_ms : now.value
  return end == null ? null : end - clock.value.start_ms
})
const current = computed(() => clock.value.current_since_ms == null ? null : now.value - clock.value.current_since_ms)
const rows = computed(() => elapsedRows(props.progress, now.value))
const maxDuration = computed(() => Math.max(1, ...rows.value.map(row => row.duration || 0)))
const formatter = new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit',
  day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23' })
const stamp = date => date == null ? '时间未记录' : formatter.format(date)
</script>

<style scoped>
.timing { font-variant-numeric: tabular-nums; margin-top: 15px; font-size: 13px; color: #38546c; }
.metrics { display: grid; grid-template-columns: 1fr 1fr; border: 1px solid #dae6ef; background: #ffffffcf; border-radius: 12px; }
.metrics div { display: grid; gap: 3px; padding: 12px 14px; align-content: start; }
.primary { color: var(--ink); border-right: 1px solid #dae6ef; }
.metrics strong { font-size: 19px; line-height: 1.5; }
.metrics .date { font-size: 16px; }
small { color: #526d82; font-size: 12px; font-weight: 400; }
summary { cursor: pointer; padding: 13px 0 6px; font-weight: 700; }
summary small { float: right; }
.segment { display: grid; grid-template-columns: 1.15fr 1.5fr 1fr; align-items: center; gap: 8px; padding: 5px 0; }
.segment small { margin-left: 6px; font-size: 11px; }
.rail { background: #dae6ef; border-radius: 4px; height: 6px; }
.rail i { display: block; background: #529e98; height: 100%; border-radius: inherit; min-width: 3px; }
.segment b { text-align: right; font-weight: 600; }
.active { color: var(--ink); font-weight: 700; }
.active i { background: var(--mark); }
@media(max-width: 600px) {
  .metrics div { padding: 9px 8px; }
  .metrics strong, .metrics .date { font-size: 15px; }
  small { font-size: 11px; }
  .segment { grid-template-columns: 1fr auto; gap: 4px; font-size: 12px; }
  .rail { grid-row: 2; grid-column: 1/-1; height: 4px; }
}
</style>
