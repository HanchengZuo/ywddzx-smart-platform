<template>
  <dialog ref="modal" aria-labelledby="exchange-title" @cancel="onCancel" @close="reset">
    <header>
      <div><small>巡检规范库 · EXCEL</small><h2 id="exchange-title">{{ preview ? '核对导入变更' : '批量导入内部规范' }}</h2></div>
      <button type="button" :disabled="busy" aria-label="关闭" @click="modal.close()">×</button>
    </header>
    <main>
      <template v-if="!preview">
        <div class="guide">
          <strong>先导出当前规范，再在 Excel 中编辑</strong>
          <p>保留内部规范 ID 即更新，留空则新增。文件中未列出的规范不会被删除。</p>
          <p>每行至少填写一个外部规范 ID，多个 ID 用顿号分隔，允许多条内部规范共用。标签按群组填写，多选请换行；清空标签会解除该组关联。</p>
          <p>停用后永久封存。已封存行请保持原样，使用新版外部规范时请另起一行。</p>
          <button :disabled="busy" @click="download('xlsx')">下载当前 Excel</button>
        </div>
        <button class="upload" :disabled="busy" @click="picker.click()">
          <strong>{{ busy ? '正在校验文件…' : '选择 Excel 文件' }}</strong>
          <span>.xlsx · 最大 5 MB · 先校验预览，不直接写入</span>
        </button>
        <details class="legacy">
          <summary>整库备份与恢复（JSON）</summary>
          <p>恢复将覆盖全部内部规范、标签群组和挂载关系。日常增改请使用上方 Excel。</p>
          <button :disabled="busy" @click="download('json')">导出 JSON 备份</button>
          <p v-if="hasArchives">已有封存记录，禁止整库覆盖。请改用 Excel 增改启用中的规范。</p>
          <button v-else :disabled="busy" @click="restore">恢复 JSON 备份</button>
        </details>
      </template>
      <template v-else>
        <p class="file">{{ file.name }} · 以下变更尚未写入</p>
        <div class="counts">
          <button v-for="(label, key) in labels" :key="key" :class="key"
            :disabled="key === 'unchanged' || !preview.counts[key]"
            :aria-pressed="filter === key" @click="selectFilter(key)">
            {{ label }}<b>{{ preview.counts[key] }}</b>
          </button>
        </div>
        <p v-if="preview.errors.length" class="error">请修正全部错误后重新上传，本次不会导入任何行。</p>
        <p v-else-if="!preview.changes.length">文件与当前规范一致，无需导入。</p>
        <p v-else>点击数量可筛选，展开行可核对变更。内容变更将同步至引用该规范的问题。</p>
        <div v-for="row in visibleRows" :key="row.row" class="entry">
          <p v-if="row.message" class="error">第 {{ row.row }} 行 · {{ row.message }}</p>
          <details v-else>
            <summary>
              第 {{ row.row }} 行 · {{ labels[row.action] }} {{ row.code || '（自动编号）' }}
              <span>{{ row.fields.map(field => field.label).join('、') }}</span>
            </summary>
            <div v-for="field in row.fields" :key="field.label" class="difference">
              <strong>{{ field.label }}</strong>
              <div v-if="row.code"><small>修改前</small>{{ field.before || '空' }}</div>
              <div class="after"><small>{{ row.code ? '修改后' : '新增值' }}</small>{{ field.after || '清空' }}</div>
            </div>
          </details>
        </div>
        <nav v-if="pages > 1">
          <button :disabled="page === 1" @click="page--">上一页</button>
          {{ page }} / {{ pages }}
          <button :disabled="page === pages" @click="page++">下一页</button>
        </nav>
      </template>
      <p v-if="error" class="error" role="alert">{{ error }}</p>
    </main>
    <footer>
      <input ref="picker" type="file" hidden accept=".xlsx" @change="choose" />
      <button v-if="file" :disabled="busy" @click="picker.click()">重新选择</button>
      <button :disabled="busy" @click="modal.close()">取消</button>
      <button v-if="preview" class="primary" :disabled="busy || !preview.token" @click="submit('confirm')">
        {{ busy ? '正在导入…' : '确认导入' }}
      </button>
    </footer>
  </dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import axios from 'axios'

const props = defineProps({ userId: { type: String, required: true }, hasArchives: Boolean })
const emit = defineEmits(['imported', 'download', 'restore'])
const labels = { created: '新增', updated: '更新', unchanged: '无变化', errors: '错误' }
const modal = ref(null)
const picker = ref(null)
const file = ref(null)
const busy = ref(false)
const error = ref('')
const preview = ref(null)
const filter = ref('')
const page = ref(1)
const pageSize = 15
const rows = computed(() => {
  if (!preview.value) return []
  if (filter.value === 'errors') return preview.value.errors
  return preview.value.changes.filter(row => !filter.value || row.action === filter.value)
})
const pages = computed(() => Math.ceil(rows.value.length / pageSize))
const visibleRows = computed(() => rows.value.slice((page.value - 1) * pageSize, page.value * pageSize))

function selectFilter(key) {
  filter.value = filter.value === key ? '' : key
  page.value = 1
}
function reset() {
  file.value = preview.value = null
  error.value = filter.value = ''
  page.value = 1
}
function onCancel(event) {
  if (busy.value) event.preventDefault()
}
function download(format) {
  modal.value.close()
  emit('download', format)
}
function restore() {
  modal.value.close()
  emit('restore')
}
function choose(event) {
  const selected = event.target.files?.[0]
  if (!selected || busy.value) return
  reset()
  event.target.value = ''
  file.value = selected
  submit('preview')
}
async function submit(action) {
  if (busy.value || !file.value || (action === 'confirm' && !preview.value?.token)) return
  busy.value = true
  error.value = ''
  try {
    const form = new FormData()
    form.append('file', file.value)
    form.append('user_id', props.userId)
    if (action === 'confirm') form.append('token', preview.value.token)
    const { data } = await axios.post('/api/management/internal-standards/excel/' + action, form)
    if (action === 'preview') {
      preview.value = data
      filter.value = data.errors.length ? 'errors' : ''
    } else {
      modal.value.close()
      emit('imported', data.message)
    }
  } catch (err) {
    error.value = err.response?.data?.error || '请求失败，请刷新并核对当前规范后重试。'
    if (preview.value) preview.value.token = ''
  } finally {
    busy.value = false
  }
}
defineExpose({ open: () => modal.value.showModal() })
</script>

<style scoped>
dialog {
  margin: auto;
  padding: 0;
  border: none;
  border-radius: 20px;
  width: min(820px, 94vw);
  max-height: 88dvh;
  color: #142d42;
  box-shadow: 0 24px 75px #091b3833;
}
dialog[open] { display: flex; flex-direction: column; }
dialog::backdrop { background: #10233977; backdrop-filter: blur(4px); }
header, footer, nav { display: flex; gap: 10px; align-items: center; }
header, footer { justify-content: space-between; padding: 18px 24px; background: #f5f9fb; }
header { border-bottom: 1px solid #dae6ee; }
h2 { font-size: 21px; margin: 4px 0 0; }
small { color: #14726f; font-weight: 700; display: block; margin-bottom: 4px; }
main { padding: 22px 24px; overflow: auto; overscroll-behavior: contain; font-size: 14px; line-height: 1.65; overflow-wrap: anywhere; }
p { color: #526b7d; margin: 6px 0 12px; }
button { cursor: pointer; background: white; color: #164055; border: 1px solid #ccdde7; border-radius: 10px; min-height: 38px; padding: 7px 13px; font-weight: 700; }
button:disabled { cursor: default; opacity: .65; }
button:hover:not(:disabled), button[aria-pressed=true] { border-color: #0b857a; background: #edfafa; }
header button { font-size: 20px; }
.upload { margin: 20px 0; width: 100%; padding: 28px 10px; border: 1px dashed #62b1ae; background: #f2fbfa; color: #09675f; font-size: 16px; }
.upload span { display: block; font-size: 12px; margin-top: 8px; font-weight: 500; }
summary { cursor: pointer; font-weight: 700; padding: 10px 0; }
summary span { margin-inline-start: 10px; font-weight: 400; color: #607788; }
.legacy { color: #5b7182; }
.legacy button + button { margin-left: 8px; color: #b23828; }
.file { margin-top: 0; }
.counts { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin: 12px 0; }
.counts button { padding: 10px; text-align: left; }
.counts b { display: block; font-size: 23px; margin-top: 4px; font-variant-numeric: tabular-nums; }
.counts .created { color: #08776a; }
.counts .updated { color: #1656ac; }
.counts .errors, .error { color: #b73c2a; }
.entry { border-top: 1px solid #dfebf0; }
.difference { display: grid; grid-template-columns: 110px repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0 0 12px; }
.difference div { white-space: pre-wrap; background: #f4f7fa; padding: 10px; border-radius: 8px; }
.difference .after { background: #ebfaf5; }
.difference div:only-of-type { grid-column: 2 / -1; }
nav { justify-content: center; margin-top: 12px; }
footer { justify-content: flex-end; border-top: 1px solid #dae6ee; }
footer button.primary { background: #0f766e; color: white; border-color: #0f766e; }
footer button.primary:hover:not(:disabled) { background: #105e59; }
@media (max-width: 600px) {
  header, footer, main { padding: 14px; }
  .counts { grid-template-columns: 1fr 1fr; }
  .difference { display: flex; flex-direction: column; }
  footer button { padding-inline: 8px; }
}
</style>
