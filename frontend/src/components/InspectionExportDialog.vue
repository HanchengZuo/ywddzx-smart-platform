<template>
  <dialog v-if="exportDialog.visible" ref="exportModalRef" class="image-modal-content issue-export-modal"
    aria-labelledby="issue-export-title" aria-describedby="issue-export-description"
    @cancel.prevent="closeExportDialog">
    <header class="export-modal-header">
      <div class="export-heading">
        <span class="export-file-mark" aria-hidden="true">XLSX</span>
        <div>
          <h3 id="issue-export-title">导出{{ highlight ? "亮点" : "巡检问题" }}数据</h3>
          <p id="issue-export-description">确认数据范围，选择需要保留的内容</p>
        </div>
      </div>
      <button class="close-btn" type="button" :disabled="exportDialog.submitting"
        aria-label="关闭导出窗口" @click="closeExportDialog">×</button>
    </header>

    <div class="issue-export-body">
      <aside class="export-sidebar" aria-label="导出数据概览">
      <div class="export-overview-label">本次导出</div>
      <div class="export-summary-grid">
        <div class="export-summary-card primary">
          <strong>{{ exportDialog.selectedCount.toLocaleString() }}<small>条{{ noun }}</small></strong>
          <em>全部已应用的筛选结果，非仅当前页</em>
        </div>
        <div class="export-summary-card">
          <span>文件最多保留 <b>7 天</b></span>
          <em>生成后可随时回来下载</em>
        </div>
      </div>

      <section class="export-filter-panel">
        <div class="export-section-title">已应用筛选 <small>{{ exportFilterChips.length }} 项</small></div>
        <div v-if="exportFilterChips.length" class="export-filter-chips">
          <span v-for="chip in exportFilterChips" :key="chip.key"><b>{{ chip.label }}</b>{{ chip.value }}</span>
        </div>
        <div v-else class="export-empty-filter">未设置筛选条件，将导出当前权限范围内的全部{{ noun }}。</div>
      </section>

      <details class="export-notice">
        <summary>文件内容与兼容性说明</summary>
        <p>不同检查表分别写入独立工作表。<template v-if="!highlight">外部规范按检查表原字段展开，内部规范保留ID和详情。</template>照片默认包含，可取消以减少生成时间和文件体积；旧版 Excel、WPS 请优先使用兼容模式，避免出现 #VALUE!。</p>
      </details>
      </aside>

      <div class="export-settings">
      <div v-if="hasSelectedExportPhotoField" class="export-photo-mode-panel">
        <div class="export-section-title">照片写入方式 <small>已选照片字段时生效</small></div>
        <div class="export-photo-mode-options">
          <label class="export-photo-mode-option" :class="{ active: exportDialog.photoMode === 'compatible' }">
            <input v-model="exportDialog.photoMode" type="radio" value="compatible"
              :disabled="Boolean(exportDialog.taskId || exportDialog.submitting)" />
            <span>
              <strong>兼容模式 <i>推荐</i></strong>
              <em>图片随单元格移动、缩放，适合不同版本的 Excel 和 WPS。</em>
            </span>
          </label>
          <label class="export-photo-mode-option" :class="{ active: exportDialog.photoMode === 'embedded' }">
            <input v-model="exportDialog.photoMode" type="radio" value="embedded"
              :disabled="Boolean(exportDialog.taskId || exportDialog.submitting)" />
            <span>
              <strong>新版嵌入模式</strong>
              <em>真正置于单元格中，仅适合支持该格式的新版 Excel / WPS。</em>
            </span>
          </label>
        </div>
      </div>

      <div class="export-field-panel">
        <div class="export-field-panel-head">
          <div>
            <div class="export-section-title">导出字段选择</div>
            <p>默认全选，取消不需要的字段即可。</p>
          </div>
          <div class="export-field-actions">
            <span>已选 {{ selectedExportFieldCount }} / {{ exportFieldOptions.length }}</span>
            <button class="btn btn-secondary btn-sm" type="button" :disabled="Boolean(exportDialog.taskId || exportDialog.submitting)"
              @click="setAllExportFields(true)">一键全选</button>
            <button class="btn btn-secondary btn-sm" type="button" :disabled="Boolean(exportDialog.taskId || exportDialog.submitting)"
              @click="invertExportFields">一键反选</button>
          </div>
        </div>

        <div class="export-field-groups">
          <section v-for="group in exportFieldGroups" :key="group.title" class="export-field-group">
            <h4>{{ group.title }}<span>{{ group.options.filter(option => exportDialog.includeFields[option.key]).length }} / {{ group.options.length }}</span></h4>
            <div class="export-field-options">
              <label v-for="option in group.options" :key="option.key" class="export-field-option"
                :class="{ disabled: !canSelectExportField(option), photo: option.photo, selected: exportDialog.includeFields[option.key] }">
                <input v-model="exportDialog.includeFields[option.key]" type="checkbox"
                  :disabled="!canSelectExportField(option)" />
                <span>{{ option.label }}</span>
                <em>{{ option.help }}</em>
              </label>
            </div>
          </section>
        </div>
      </div>

      <div v-if="exportDialog.taskId" class="export-task-panel" :class="exportDialog.status" role="status" aria-live="polite">
        <div class="export-task-head">
          <div>
            <span>任务状态</span>
            <strong>{{ exportStatusLabel }}</strong>
          </div>
          <em v-if="exportDialog.fileSizeLabel">文件大小 {{ exportDialog.fileSizeLabel }}</em>
          <em v-if="exportDialog.expiresAt">文件保留至 {{ exportDialog.expiresAt }}</em>
        </div>
        <div class="export-progress">
          <div class="export-progress-bar" :style="{ width: exportProgressWidth }"></div>
        </div>
        <p v-if="exportDialog.status === 'completed'">
          <strong v-if="exportDialog.cacheReused">已复用相同数据与选项的历史文件，无需重复生成。</strong>
          Excel 文件已生成，共导出 {{ exportDialog.exportedCount }} 条数据，可以直接下载。
          <template v-if="exportDialog.fileSizeLabel"> 文件大小：{{ exportDialog.fileSizeLabel }}。</template>
        </p>
        <p v-else-if="exportDialog.status === 'failed'" class="export-error-text">
          {{ exportDialog.error || '导出失败，请稍后重试。' }}
        </p>
        <p v-else>系统正在后台整理数据并生成 Excel，数据量较大时请稍候。</p>
      </div>

      <div v-if="exportDialog.error && (!exportDialog.taskId || exportDialog.status === 'completed')" class="form-error" role="alert">{{ exportDialog.error }}</div>
      <p v-if="exportDownloadNotice" class="export-download-notice" role="status">{{ exportDownloadNotice }}</p>
      </div>
    </div>

    <footer class="export-actions">
      <div class="export-action-summary" aria-live="polite">
        <strong>{{ exportDialog.taskId ? exportStatusLabel : `已选 ${selectedExportFieldCount} 项字段` }}</strong>
        <span>{{ ['pending', 'running'].includes(exportDialog.status) ? '任务在后台生成，关闭窗口不影响导出' : exportDialog.status === 'completed' ? '文件已就绪，可下载或重新配置导出' : hasSelectedExportPhotoField ? '含照片 · ' + (exportDialog.photoMode === 'compatible' ? '兼容模式' : '新版嵌入模式') : '仅导出文字数据' }}</span>
      </div>
      <div class="export-action-buttons">
      <button class="btn btn-secondary" type="button" :disabled="exportDialog.submitting"
        @click="closeExportDialog">
        关闭
      </button>
      <button v-if="exportDialog.taskId && ['completed', 'failed'].includes(exportDialog.status)"
        class="btn btn-secondary" type="button" :disabled="exportDialog.downloading"
        @click="resetExportDialogForCurrentFilters">
        重新按当前筛选导出
      </button>
      <button v-if="exportDialog.status !== 'completed'" class="btn btn-primary" type="button"
        :disabled="exportDialog.submitting || exportDialog.status === 'pending' || exportDialog.status === 'running'"
        @click="submitIssueExportTask">
        {{ exportDialog.submitting || exportDialog.status === 'pending' || exportDialog.status === 'running' ?
          '生成中...'
          : '生成 Excel' }}
      </button>
      <button v-else class="btn btn-primary" type="button" :disabled="exportDialog.downloading"
        @click="downloadIssueExport">
        {{ exportDialog.downloading ? '准备下载...' : '下载Excel文件' }}
      </button>
      </div>
    </footer>
  </dialog>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, ref, toRefs, watch } from 'vue'
import axios from 'axios'
import { issueExportFilterChips, beginIssueExportDownload } from '@/utils/issueExport'

const props = defineProps({
  highlight: Boolean,
  totalRecords: Number,
  hideInspectorContactInfo: Boolean,
  exportFieldGroups: { type: Array, required: true },
  exportPhotoFieldKeys: { type: Array, required: true },
  query: { type: Function, required: true },
  summary: { type: Function, required: true }
})
const { totalRecords, hideInspectorContactInfo } = toRefs(props)
const noun = props.highlight ? '亮点' : '问题'
const emit = defineEmits(['notice'])
const showActionMessage = (text, type) => emit('notice', text, type)
const hiddenInspectorColumnKeys = new Set(['inspector', 'inspector_phone'])
const exportFieldOptions = props.exportFieldGroups.flatMap(group => group.options)
const exportDialog = ref({
  visible: false,
  submitting: false,
  downloading: false,
  taskId: '',
  status: 'idle',
  error: '',
  selectedCount: 0,
  exportedCount: 0,
  fileName: '',
  fileSizeLabel: '',
  expiresAt: '',
  filterSummary: {},
  includeFields: {},
  photoMode: 'compatible'
})
const exportModalRef = ref(null)
const exportDownloadNotice = ref('')
watch(() => exportDialog.value.visible, async (visible) => {
  if (!visible) exportModalRef.value?.close()
  await nextTick()
  if (visible && exportModalRef.value && !exportModalRef.value.open) exportModalRef.value.showModal()
})
let exportPollTimer = null
const exportFilterChips = computed(() => issueExportFilterChips(exportDialog.value.filterSummary, props.highlight))

const exportStatusLabel = computed(() => {
  const labels = {
    idle: '待提交',
    pending: '排队中',
    running: '生成中',
    completed: '已完成',
    failed: '生成失败'
  }
  return labels[exportDialog.value.status] || '准备中'
})

const exportProgressWidth = computed(() => {
  const status = exportDialog.value.status
  if (status === 'completed') return '100%'
  if (status === 'running') return '72%'
  if (status === 'pending') return '32%'
  if (status === 'failed') return '100%'
  return '0%'
})
const createDefaultExportFieldOptions = () => {
  return Object.fromEntries(
    exportFieldOptions.map((option) => [
      option.key,
      hiddenInspectorColumnKeys.has(option.key) && hideInspectorContactInfo.value
        ? false
        : true
    ])
  )
}

const normalizeExportFieldOptions = (rawOptions = {}) => {
  const includeFields = rawOptions?.include_fields
  const defaults = createDefaultExportFieldOptions()
  if (!includeFields || typeof includeFields !== 'object') {
    return defaults
  }
  return Object.fromEntries(
    exportFieldOptions.map((option) => [
      option.key,
      hiddenInspectorColumnKeys.has(option.key) && hideInspectorContactInfo.value
        ? false
        : Boolean(includeFields[option.key])
    ])
  )
}

const buildExportPhotoOptionsFromFields = () => {
  return Object.fromEntries(
    props.exportPhotoFieldKeys.map((key) => [
      key,
      Boolean(exportDialog.value.includeFields[key])
    ])
  )
}

const canSelectExportField = (option) => {
  if (exportDialog.value.submitting) return false
  if (exportDialog.value.taskId) return false
  if (hiddenInspectorColumnKeys.has(option.key) && hideInspectorContactInfo.value) return false
  return true
}

const selectedExportFieldCount = computed(() => (
  exportFieldOptions.filter((option) => Boolean(exportDialog.value.includeFields[option.key])).length
))

const hasSelectedExportPhotoField = computed(() => (
  props.exportPhotoFieldKeys.some((key) => Boolean(exportDialog.value.includeFields[key]))
))

const setAllExportFields = (checked) => {
  exportDialog.value.includeFields = Object.fromEntries(
    exportFieldOptions.map((option) => [
      option.key,
      canSelectExportField(option) ? checked : Boolean(exportDialog.value.includeFields[option.key])
    ])
  )
}

const invertExportFields = () => {
  exportDialog.value.includeFields = Object.fromEntries(
    exportFieldOptions.map((option) => [
      option.key,
      canSelectExportField(option)
        ? !exportDialog.value.includeFields[option.key]
        : Boolean(exportDialog.value.includeFields[option.key])
    ])
  )
}

const resetExportDialogForCurrentFilters = () => {
  stopExportPolling()
  exportDownloadNotice.value = ''
  exportDialog.value = {
    visible: true,
    submitting: false,
    downloading: false,
    taskId: '',
    status: 'idle',
    error: '',
    selectedCount: totalRecords.value,
    exportedCount: 0,
    fileName: '',
    fileSizeLabel: '',
    expiresAt: '',
    filterSummary: props.summary(),
    includeFields: createDefaultExportFieldOptions(),
    photoMode: 'compatible'
  }
}

const openExportDialog = () => {
  if (!totalRecords.value) {
    showActionMessage('当前筛选结果为空，不能导出。', 'error')
    return
  }
  if (exportDialog.value.taskId && ['pending', 'running', 'completed', 'failed'].includes(exportDialog.value.status)) {
    exportDialog.value.visible = true
    if (['pending', 'running'].includes(exportDialog.value.status)) {
      startExportPolling()
    }
    return
  }
  resetExportDialogForCurrentFilters()
}

const closeExportDialog = () => {
  if (exportDialog.value.submitting) return
  exportDialog.value.visible = false
  if (!['pending', 'running'].includes(exportDialog.value.status)) {
    stopExportPolling()
  }
}

const stopExportPolling = () => {
  if (exportPollTimer) {
    window.clearInterval(exportPollTimer)
    exportPollTimer = null
  }
}

const applyExportTask = (task = {}) => {
  exportDialog.value.taskId = task.task_id || exportDialog.value.taskId
  exportDialog.value.status = task.status || exportDialog.value.status
  exportDialog.value.selectedCount = Number(task.selected_count ?? exportDialog.value.selectedCount) || 0
  exportDialog.value.exportedCount = Number(task.exported_count || 0)
  exportDialog.value.fileName = task.download_filename || exportDialog.value.fileName
  exportDialog.value.fileSizeLabel = task.file_size_label || ''
  exportDialog.value.expiresAt = task.expires_at || exportDialog.value.expiresAt
  exportDialog.value.filterSummary = task.filter_summary || exportDialog.value.filterSummary || {}
  exportDialog.value.includeFields = normalizeExportFieldOptions(task.export_options)
  exportDialog.value.photoMode = task.export_options?.photo_mode === 'embedded' ? 'embedded' : 'compatible'
  exportDialog.value.error = task.error_message || ''
  exportDialog.value.cacheReused = Boolean(task.cache_reused)
}

const pollIssueExportTask = async () => {
  if (!exportDialog.value.taskId) return
  try {
    const response = await axios.get(`/api/issues/export-tasks/${exportDialog.value.taskId}`, {
      params: {
        user_id: localStorage.getItem('user_id') || '',
        _ts: Date.now()
      }
    })
    applyExportTask(response.data?.task || {})
    if (['completed', 'failed'].includes(exportDialog.value.status)) {
      stopExportPolling()
      if (exportDialog.value.status === 'completed') {
        showActionMessage(noun + '导出文件已生成。', 'success')
      }
    }
  } catch (error) {
    stopExportPolling()
    exportDialog.value.status = 'failed'
    exportDialog.value.error = error?.response?.data?.error || '导出任务状态查询失败。'
  }
}

const startExportPolling = () => {
  stopExportPolling()
  pollIssueExportTask()
  exportPollTimer = window.setInterval(pollIssueExportTask, 1600)
}

const submitIssueExportTask = async () => {
  if (!totalRecords.value) {
    exportDialog.value.error = '当前筛选结果为空，不能导出。'
    return
  }
  if (!selectedExportFieldCount.value) {
    exportDialog.value.error = '请至少选择一个导出字段。'
    return
  }
  try {
    exportDialog.value.submitting = true
    exportDialog.value.error = ''
    const response = await axios.post('/api/issues/export-tasks', {
      user_id: localStorage.getItem('user_id') || '',
      source: props.highlight ? 'highlights' : 'issues',
      filter_query: props.query(),
      filter_summary: props.summary(),
      export_options: {
        include_fields: { ...exportDialog.value.includeFields },
        include_photos: buildExportPhotoOptionsFromFields(),
        photo_mode: exportDialog.value.photoMode
      }
    })
    applyExportTask(response.data?.task || {})
    if (exportDialog.value.status === 'completed') {
      showActionMessage('已复用历史 Excel 文件，可以直接下载。', 'success')
    } else {
      startExportPolling()
    }
  } catch (error) {
    exportDialog.value.error = error?.response?.data?.error || '导出任务提交失败。'
    exportDialog.value.status = 'failed'
  } finally {
    exportDialog.value.submitting = false
  }
}

const downloadIssueExport = async () => {
  if (!exportDialog.value.taskId) return
  try {
    exportDialog.value.downloading = true
    exportDialog.value.error = ''
    exportDownloadNotice.value = ''
    const taskId = exportDialog.value.taskId
    const response = await axios.post(`/api/issues/export-tasks/${taskId}/download-link`)
    beginIssueExportDownload(taskId, response.data.download_url, exportDialog.value.fileName, document, window.location.origin)
    exportDownloadNotice.value = '已交给浏览器下载。请在浏览器下载列表查看实时进度；已开始的下载不受关闭本页面影响。'
    showActionMessage('已开始下载，请查看浏览器下载列表。', 'success')
  } catch (error) {
    exportDialog.value.error = error?.response?.data?.error || '导出文件下载失败。'
  } finally {
    exportDialog.value.downloading = false
  }
}
onBeforeUnmount(stopExportPolling)
defineExpose({ open: openExportDialog, visible: computed(() => exportDialog.value.visible) })
</script>

<style scoped>
.btn {
  height: 40px;
  padding: 0 16px;
  border-radius: 10px;
  border: 1px solid #d1d5db;
  background: #fff;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.btn-sm {
  height: 34px;
  min-height: 34px;
  padding: 0 12px;
  border-radius: 9px;
  font-size: 13px;
  font-weight: 700;
}

.btn-primary {
  border-color: #1d4ed8;
  background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
  color: #fff;
  font-weight: 800;
  box-shadow: 0 10px 22px rgba(37, 99, 235, 0.2);
}

.btn-primary:hover:not(:disabled) {
  background: linear-gradient(135deg, #1d4ed8 0%, #1e40af 100%);
}
.btn-secondary { color: #334155; font-weight: 700; }
.btn:disabled { cursor: not-allowed; opacity: .55; }
.image-modal-content {
  width: min(1000px, 100%);
  background: #fff;
  border-radius: 18px;
  overflow: hidden;
}
.close-btn {
  border: none;
  background: transparent;
  font-size: 28px;
  line-height: 1;
  cursor: pointer;
}

.issue-export-modal {
  width: min(1120px, calc(100vw - 48px));
  max-width: none;
  max-height: min(90dvh, 940px);
  margin: auto;
  padding: 0;
  border: 1px solid #dbe4ee;
  color: #0f172a;
  font: inherit;
  box-shadow: 0 28px 100px #0f172a40;
}

.issue-export-modal[open] {
  display: flex;
  flex-direction: column;
}

.issue-export-modal::backdrop {
  background: #0f172a80;
  backdrop-filter: blur(4px);
}

.export-modal-header {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  padding: 22px 26px;
  border-bottom: 1px solid #e2e8f0;
  background: #fff;
}

.export-heading {
  display: flex;
  align-items: center;
  gap: 14px;
  min-width: 0;
}

.export-file-mark {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 48px;
  height: 52px;
  border: 1px solid #a7ddd1;
  border-radius: 10px;
  background: linear-gradient(145deg, #e6f7f1, #f4fcf9);
  color: #087760;
  font-size: 11px;
  font-weight: 900;
  letter-spacing: 1px;
}

.export-heading h3 {
  margin: 0;
  font-size: 21px;
  font-weight: 800;
  letter-spacing: -.4px;
}

.export-heading p {
  margin: 6px 0 0;
  font-size: 13px;
  color: #64748b;
}

.issue-export-body {
  display: grid;
  grid-template-columns: 260px minmax(0, 1fr);
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  scrollbar-gutter: stable;
  background: #f8fafc;
}

.export-sidebar {
  min-width: 0;
  padding: 24px 20px;
  border-right: 1px solid #e2e8f0;
  background: linear-gradient(160deg, #eff6fc, #f6fafb 70%);
}

.export-overview-label {
  color: #536b83;
  font-size: 12px;
  font-weight: 800;
  letter-spacing: 2px;
}

.export-settings {
  min-width: 0;
  padding: 20px;
}

.export-notice {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid #dbe4ee;
}

.export-notice summary {
  color: #526a80;
  cursor: pointer;
  font-size: 12px;
  line-height: 1.8;
  font-weight: 700;
}

.export-section-title {
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 6px;
  color: #0f172a;
  font-size: 14px;
  font-weight: 800;
}

.export-section-title small {
  color: #64748b;
  font-size: 11px;
  font-weight: 500;
}

.export-notice p {
  margin: 6px 0 0;
  color: #475569;
  font-size: 13px;
  line-height: 1.8;
}

.export-summary-grid {
  display: grid;
  gap: 16px;
  margin: 12px 0 24px;
}

.export-summary-card {
  min-width: 0;
  padding: 0;
}

.export-summary-card.primary {
  padding-bottom: 20px;
  border-bottom: 1px solid #dbe4ee;
}

.export-summary-card span,
.export-summary-card em,
.export-task-head span,
.export-task-head em {
  display: block;
  color: #64748b;
  font-size: 12px;
  font-style: normal;
  font-weight: 800;
}

.export-summary-card strong {
  display: block;
  margin: 0 0 8px;
  color: #154e78;
  font-size: 42px;
  font-weight: 800;
  line-height: 1.2;
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}

.export-summary-card strong small {
  margin-left: 8px;
  color: #64748b;
  font-size: 12px;
  font-weight: 500;
}

.export-summary-card b {
  color: #334155;
}

.export-filter-panel,
.export-field-panel,
.export-photo-mode-panel,
.export-task-panel {
  margin-top: 16px;
  padding: 16px;
  border: 1px solid #dbe4ee;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.92);
}

.export-photo-mode-panel {
  margin-top: 0;
}

.export-filter-panel {
  margin: 0;
  padding: 0;
  border: 0;
  background: none;
}

.export-photo-mode-options {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin-top: 12px;
}

.export-photo-mode-option {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 10px;
  align-items: flex-start;
  min-width: 0;
  padding: 13px 14px;
  border: 1px solid #dbe4ee;
  border-radius: 10px;
  background: #fff;
  cursor: pointer;
  transition: border-color 0.18s ease, box-shadow 0.18s ease, transform 0.18s ease;
}

.export-photo-mode-option.active {
  border-color: #5189b8;
  background: #f2f8ff;
  box-shadow: inset 0 0 0 1px #5189b8;
}

.export-photo-mode-option input {
  width: 16px;
  height: 16px;
  margin-top: 2px;
  accent-color: #0284c7;
}

.export-photo-mode-option span,
.export-photo-mode-option strong,
.export-photo-mode-option em {
  display: block;
  min-width: 0;
}

.export-photo-mode-option strong {
  color: #0f172a;
  font-size: 13px;
  font-weight: 950;
}

.export-photo-mode-option i {
  display: inline-block;
  margin-left: 4px;
  padding: 1px 5px;
  border-radius: 4px;
  color: #087760;
  background: #ddf3e9;
  font-size: 10px;
  font-style: normal;
}

.export-photo-mode-option em {
  margin-top: 5px;
  color: #64748b;
  font-size: 12px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.65;
}

.export-field-panel-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
  flex-wrap: wrap;
}

.export-field-panel p {
  margin: 5px 0 0;
  color: #64748b;
  font-size: 13px;
  line-height: 1.8;
}

.export-field-actions {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

.export-field-actions span {
  min-height: 30px;
  display: inline-flex;
  align-items: center;
  padding: 0 10px;
  border-radius: 999px;
  background: #eff6ff;
  color: #1d4ed8;
  font-size: 12px;
  font-weight: 900;
}

.export-field-groups {
  display: flex;
  flex-direction: column;
  gap: 12px;
  margin-top: 14px;
}

.export-field-group {
  padding-top: 14px;
  border-top: 1px solid #e2e8f0;
}

.export-field-group h4 {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 0 0 10px;
  color: #0f172a;
  font-size: 13px;
  font-weight: 950;
}

.export-field-group h4>span {
  color: #7a8ca0;
  font-size: 11px;
  font-weight: 500;
  font-variant-numeric: tabular-nums;
}

.export-field-options {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.export-field-option {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  grid-template-areas:
    "check title"
    "check help";
  align-items: start;
  column-gap: 9px;
  row-gap: 4px;
  min-height: 58px;
  padding: 10px;
  border: 1px solid #dbe4ee;
  border-radius: 8px;
  background: #fff;
  cursor: pointer;
}

.export-field-option.selected {
  border-color: #b6cce2;
  background: #f6faff;
}

.export-field-option.photo span::after {
  content: '照片';
  margin-left: 5px;
  color: #167567;
  font-size: 10px;
  font-weight: 500;
}

.export-field-option:focus-within,
.export-photo-mode-option:focus-within {
  outline: 2px solid #2563eb;
  outline-offset: 2px;
}

.export-field-option input {
  grid-area: check;
  width: 16px;
  height: 16px;
  margin-top: 2px;
  accent-color: #2563eb;
}

.export-field-option span {
  grid-area: title;
  color: #0f172a;
  font-size: 13px;
  font-weight: 950;
}

.export-field-option em {
  grid-area: help;
  color: #64748b;
  font-size: 11px;
  font-style: normal;
  font-weight: 700;
  line-height: 1.6;
}

.export-field-option.disabled {
  cursor: not-allowed;
  opacity: 0.62;
}

.export-filter-chips {
  display: grid;
  gap: 10px;
  margin-top: 12px;
}

.export-filter-chips span {
  display: block;
  max-width: 100%;
  padding: 9px 10px;
  border: 1px solid #dce6f0;
  border-radius: 8px;
  background: #ffffffaa;
  color: #334155;
  font-size: 12px;
  font-weight: 500;
  line-height: 1.65;
  word-break: break-word;
}

.export-filter-chips b {
  display: block;
  margin-bottom: 3px;
  color: #708298;
  font-size: 11px;
  font-weight: 500;
}

.export-empty-filter {
  margin-top: 10px;
  color: #64748b;
  font-size: 13px;
  line-height: 1.8;
}

.export-task-panel.completed {
  border-color: #bbf7d0;
  background: #f0fdf4;
}

.export-task-panel.failed {
  border-color: #fecaca;
  background: #fef2f2;
}

.export-task-head {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 12px;
}

.export-task-head strong {
  display: block;
  margin-top: 5px;
  color: #0f172a;
  font-size: 18px;
  font-weight: 950;
}

.export-progress {
  height: 10px;
  overflow: hidden;
  border-radius: 999px;
  background: #e2e8f0;
}

.export-progress-bar {
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #2563eb 0%, #14b8a6 100%);
  transition: width 0.35s ease;
}

.export-task-panel.running .export-progress-bar,
.export-task-panel.pending .export-progress-bar {
  background-size: 200% 100%;
  animation: exportProgressFlow 1.2s linear infinite;
}

.export-task-panel.failed .export-progress-bar {
  background: #ef4444;
}

.export-task-panel p {
  margin: 12px 0 0;
  color: #475569;
  font-size: 13px;
  line-height: 1.8;
}

.export-error-text {
  color: #b91c1c !important;
  font-weight: 900;
}

.export-download-notice {
  padding: 12px 14px;
  border: 1px solid #b9dfd3;
  border-radius: 10px;
  background: #eefaf5;
  color: #16624f;
  font-size: 13px;
  line-height: 1.8;
}

.export-actions {
  flex-shrink: 0;
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 16px;
  margin: 0;
  padding: 16px 20px;
  border-top: 1px solid #e5e7eb;
  background: #fff;
}

.export-action-summary {
  display: grid;
  gap: 4px;
  min-width: 0;
}

.export-action-summary strong {
  color: #334155;
  font-size: 13px;
}

.export-action-summary span {
  color: #64748b;
  font-size: 11px;
  line-height: 1.6;
}

.export-action-buttons {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex-wrap: wrap;
}

@keyframes exportProgressFlow {
  0% {
    background-position: 0% 50%;
  }

  100% {
    background-position: 200% 50%;
  }
}
.form-error {
  margin-top: 14px;
  padding: 12px 14px;
  border-radius: 14px;
  border: 1px solid #fecaca;
  background: #fef2f2;
  color: #dc2626;
  font-size: 14px;
  font-weight: 800;
  line-height: 1.7;
}
@media (max-width: 1200px) {
  .issue-export-body {
    grid-template-columns: 230px minmax(0, 1fr);
  }

  .export-field-options {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
@media (max-width: 768px) {
  .issue-export-modal {
    width: calc(100vw - 20px);
    max-height: calc(100dvh - 20px);
    border-radius: 16px;
  }

  .issue-export-body {
    display: block;
    padding: 0;
  }

  .export-modal-header {
    padding: 16px;
  }

  .export-file-mark {
    display: none;
  }

  .export-heading h3 {
    font-size: 18px;
  }

  .export-sidebar {
    padding: 16px;
    border-right: 0;
    border-bottom: 1px solid #e2e8f0;
  }

  .export-settings {
    padding: 14px;
  }

  .export-task-head {
    align-items: stretch;
    flex-direction: column;
  }

  .export-summary-grid {
    grid-template-columns: minmax(0, 1fr) auto;
    align-items: center;
    gap: 12px;
    margin-bottom: 16px;
  }

  .export-summary-card.primary {
    padding-bottom: 0;
    border-bottom: 0;
  }

  .export-summary-card strong {
    font-size: 32px;
  }

  .export-summary-card em {
    font-size: 11px;
  }

  .export-field-panel-head {
    align-items: stretch;
    flex-direction: column;
  }

  .export-field-actions {
    justify-content: flex-start;
  }

  .export-field-actions .btn {
    width: auto;
    min-height: 36px;
  }

  .export-field-options {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .export-photo-mode-options {
    grid-template-columns: 1fr;
  }

  .export-filter-chips span {
    width: 100%;
    justify-content: flex-start;
    border-radius: 12px;
    padding: 8px 10px;
  }

  .export-actions {
    align-items: stretch;
    flex-direction: column;
    gap: 10px;
    padding: 14px;
  }

  .export-action-summary {
    display: flex;
    justify-content: space-between;
    flex-wrap: wrap;
    gap: 4px 12px;
  }

  .export-action-buttons {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .export-action-buttons .btn:last-child:nth-child(3) {
    grid-column: 1 / -1;
  }
}
</style>
