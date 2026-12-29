<template>
  <footer class="issue-export">
    <div class="summary">
      <div class="summary-line">
        <strong>非油检查问题清单</strong>
        <span v-if="!busy && !failed">已选参与 <b>{{ included }}</b> 条 · 重点问题 <b>{{ keyCount }}</b> 条</span>
      </div>
      <p v-if="failed" role="alert">问题库或分类读取失败，请刷新后再导出。</p>
      <p v-else-if="pending">{{ pending }} 条问题尚无重点分类结果，清单中将标为“待分类”。</p>
      <p v-else>按已保存的检查项目和重点问题分类导出，含原始问题 ID 和现场照片。</p>
      <p v-if="error" role="alert">{{ error }}</p>
    </div>
    <button type="button" :disabled="busy || failed || !included || downloading"
      :aria-busy="downloading" @click="download">
      <svg v-if="!downloading" viewBox="0 0 24 24" width="17" height="17" fill="none"
        stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <path d="M12 3v12m-5-5 5 5 5-5M4 16v4h16v-4"/>
      </svg>
      <span aria-live="polite">{{ downloading ? '正在生成清单…' : '导出为 Excel' }}</span>
    </button>
  </footer>
</template>

<script setup>
import { ref } from 'vue'
import { downloadStandardFile } from '@/utils/standardDownload.js'

const props = defineProps({
  month: String, dateFrom: String, dateTo: String, included: Number, keyCount: Number,
  pending: Number, busy: Boolean, failed: Boolean
})
const downloading = ref(false)
const error = ref('')

async function download() {
  if (downloading.value || !props.included || props.busy || props.failed) return
  downloading.value = true
  error.value = ''
  try {
    await downloadStandardFile({
      url: '/api/inspection-reports/non-oil-issues.xlsx',
      params: { month: props.month, date_from: props.dateFrom, date_to: props.dateTo },
      timeout: 180000
    }, `${props.month}非油检查问题清单.xlsx`)
  } catch (err) {
    error.value = err.message
  } finally {
    downloading.value = false
  }
}
</script>

<style scoped>
.issue-export {
  grid-column: 1 / -1; display: flex; align-items: center; justify-content: space-between;
  gap: 16px; padding: 18px 24px; background: linear-gradient(108deg, #f2faf7, #f7fbfd);
  color: #1a3948;
}
.summary-line { display: flex; align-items: baseline; flex-wrap: wrap; gap: 6px 16px; }
.summary-line strong { font-size: 15px; }
.summary-line span { color: #45636e; font-size: 13px; }
.summary-line b { color: #087463; font-variant-numeric: tabular-nums; }
.summary p { margin: 6px 0 0; font-size: 12px; line-height: 1.65; color: #536e7f; }
.summary p[role=alert] { color: #b03629; }
.issue-export button {
  display: inline-flex; align-items: center; justify-content: center; gap: 8px; flex: none;
  background: #087363; color: white; padding: 0 18px; min-height: 42px; border-radius: 10px;
  border: 1px solid #086659; font: inherit; font-size: 14px; font-weight: 700; cursor: pointer;
}
.issue-export button:enabled:hover { background: #065c50; }
.issue-export button:disabled { opacity: .6; cursor: not-allowed; }
.issue-export button[aria-busy=true] { cursor: progress; }
@media (max-width: 640px) {
  .issue-export { padding: 16px; flex-direction: column; align-items: stretch; gap: 12px; }
}
</style>
