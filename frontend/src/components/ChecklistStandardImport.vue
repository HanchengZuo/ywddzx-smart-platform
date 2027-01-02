<template>
  <section class="excel-panel" aria-labelledby="excel-title">
    <div class="excel-scroll" ref="scroll">
      <h4 id="excel-title" ref="title" tabindex="-1">Excel 批量导入</h4>
      <p class="excel-intro">只向当前版本追加规范，不覆盖原数据，也不会自动启用版本。</p>

      <section class="excel-step">
        <div class="step-head">
          <span class="step-number">01</span>
          <h5>下载本版本模板</h5>
          <button type="button" class="excel-button template-button" :disabled="!!pending" @click="download">
            {{ pending === 'download' ? '下载中…' : '下载 Excel 模板' }}
          </button>
        </div>
        <p>先在「维护版本与字段」中配置并保存字段，再下载模板。<strong>不能修改表头、增删列或调整列顺序。</strong>字段变更后需重新下载。有规范后，本版本的字段名称和顺序将锁定。</p>
        <ul class="field-list" aria-label="模板字段顺序">
          <li v-for="(field, index) in fields" :key="field.field_key"><span>{{ index + 1 }}</span>{{ field.field_label }}</li>
        </ul>
      </section>

      <section class="excel-step">
        <div class="step-head"><span class="step-number">02</span><h5>填写并上传</h5></div>
        <p>保留两个工作表，在「规范数据」第 2 行起每行填写一条，外部规范 ID 由系统分配。请粘贴值，不使用公式或合并单元格。空行会跳过，重复行需删除。</p>
        <input ref="picker" type="file" accept=".xlsx" hidden :disabled="!!pending" @change="chooseFile" />
        <div class="upload-box">
          <div>
            <strong>{{ file?.name || '选择填写好的模板' }}</strong>
            <small>.xlsx · 最大 5 MB · 最多 1000 条 · 每格最多 3000 字</small>
          </div>
          <button type="button" class="excel-button" :disabled="!!pending" @click="picker.click()">
            {{ pending === 'preview' ? '校验中…' : file ? '重新选择' : '选择文件' }}
          </button>
        </div>
      </section>

      <p v-if="error" ref="errorPanel" class="excel-error" role="alert">{{ error }}</p>
      <section v-if="preview" ref="previewPanel" class="excel-step preview">
        <div class="step-head"><span class="step-number">03</span><h5>核对导入内容</h5></div>
        <p role="status">校验通过，待新增 <strong>{{ preview.count }} 条</strong>。以下预览前 {{ preview.sample.length }} 条，尚未写入。</p>
        <div class="preview-scroll" tabindex="0" aria-label="导入预览">
          <DataTable
            name="standard-preview" :items="preview.fields.map((name, i) => ({ name, i }))"
            :fields="[
              ['name', 'Excel 行', 156],
              ...preview.sample.map(row => ['line' + row.line, '第 ' + row.line + ' 行', 215, field => row.values[field.i]])
            ]" v-slot="{ rows: gridRows }">
            <tbody>
              <tr v-for="{ name, i } in gridRows" :key="name">
                <th scope="row">{{ name }}</th>
                <td v-for="row in preview.sample" :key="row.line">{{ row.values[i] || '—' }}</td>
              </tr>
            </tbody>
          </DataTable>
        </div>
      </section>
    </div>
    <footer>
      <button type="button" class="excel-button" :disabled="!!pending" @click="$emit('cancel')">返回清单</button>
      <button type="button" class="excel-button confirm" :disabled="!!pending || !preview" @click="submit('confirm')">
        {{ pending === 'confirm' ? '导入中…' : preview ? `确认导入 ${preview.count} 条` : '确认导入' }}
      </button>
    </footer>
  </section>
</template>

<script setup>
import DataTable from '@/components/DataTable.vue'
import axios from 'axios'
import { computed, nextTick, onMounted, ref } from 'vue'

const props = defineProps({
  tableId: { type: Number, required: true },
  versionId: { type: Number, required: true },
  fields: { type: Array, required: true },
})
const emit = defineEmits(['cancel', 'busy', 'imported'])
const url = computed(() => `/api/management/checklists/${props.tableId}/versions/${props.versionId}/standards/excel`)
const title = ref(null)
const scroll = ref(null)
const picker = ref(null)
const errorPanel = ref(null)
const previewPanel = ref(null)
const file = ref(null)
const pending = ref('')
const preview = ref(null)
const error = ref('')
onMounted(() => title.value?.focus())

function setPending(action) {
  pending.value = action
  emit('busy', Boolean(action))
}

async function showError(message) {
  error.value = message
  await nextTick()
  errorPanel.value?.scrollIntoView({ block: 'nearest' })
}

async function download() {
  if (pending.value) return
  setPending('download')
  error.value = ''
  try {
    const response = await axios.get(url.value, { responseType: 'blob' })
    const disposition = response.headers['content-disposition'] || ''
    const filename = disposition.match(/filename\*=UTF-8''([^;]+)/i)?.[1]
    const link = document.createElement('a')
    link.download = filename ? decodeURIComponent(filename) : '规范导入模板.xlsx'
    link.href = URL.createObjectURL(response.data)
    document.body.appendChild(link)
    link.click()
    link.remove()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
  } catch (e) {
    let data = e.response?.data
    if (data instanceof Blob) data = await data.text().then(JSON.parse).catch(() => null)
    await showError(data?.error || '下载失败，请刷新后重试。')
  } finally {
    setPending('')
  }
}

function chooseFile(event) {
  const selected = event.target.files?.[0]
  event.target.value = ''
  if (!selected || pending.value) return
  file.value = selected
  preview.value = null
  if (!/\.xlsx$/i.test(selected.name) || !selected.size || selected.size > 5 * 1024 * 1024) {
    return showError('请选择非空且不超过 5 MB 的 .xlsx 模板。')
  }
  submit('preview')
}

async function submit(mode) {
  if (pending.value || !file.value || (mode === 'confirm' && !preview.value)) return
  error.value = ''
  setPending(mode)
  const form = new FormData()
  form.append('file', file.value)
  form.append('mode', mode)
  if (mode === 'confirm') form.append('preview_token', preview.value.preview_token)
  let result
  try {
    const { data } = await axios.post(url.value, form)
    if (mode === 'preview') {
      preview.value = data
      await nextTick()
      scroll.value.scrollTop = previewPanel.value.offsetTop - 8
    } else {
      result = data
    }
  } catch (e) {
    preview.value = null
    await showError(e.response?.data?.error || (mode === 'preview' ? '校验失败，请重新选择文件。' : '未能确认导入结果，请先刷新清单核对。'))
  } finally {
    if (!result) setPending('')
  }
  if (result) emit('imported', result)
}
</script>

<style scoped>
.excel-panel {
  --ink: #173b50;
  --muted: #52677a;
  --green: #11685f;
  --line: #d8e4eb;
  display: flex;
  flex-direction: column;
  min-height: 0;
  flex: 1;
  color: var(--ink);
}
.excel-scroll { position: relative; overflow: auto; overscroll-behavior: contain; flex: 1; padding: 16px var(--drawer-padding); }
h4, h5, p { margin: 0; }
h4 { font-size: 19px; }
h5 { font-size: 15px; }
p { color: var(--muted); font-size: 14px; line-height: 1.65; margin-top: 9px; }
p strong { color: var(--ink); }
.excel-intro { margin-top: 4px; }
.excel-step { margin-top: 14px; padding: 16px; background: #fff; border: 1px solid var(--line); border-radius: 14px; }
.step-head, .upload-box, footer { display: flex; align-items: center; flex-wrap: wrap; gap: 9px; }
.step-number { color: var(--green); background: #e3f4ee; font-size: 12px; font-weight: 800; padding: 4px 7px; border-radius: 6px; }
.excel-button {
  min-height: 38px; padding: 6px 14px; border-radius: 10px; border: 1px solid #c2d5dd;
  font-size: 14px; font-weight: 750; background: #fff; color: var(--ink); cursor: pointer;
}
.excel-button:hover:not(:disabled) { background: #edf6f7; }
.excel-button:disabled { opacity: .55; cursor: not-allowed; }
.template-button { margin-inline-start: auto; color: var(--green); border-color: #8bbfb7; }
.field-list { display: flex; flex-wrap: wrap; gap: 6px; padding: 0; list-style: none; margin: 10px 0 0; }
.field-list li { font-size: 13px; border-radius: 6px; padding: 4px 7px; background: #f0f5f8; overflow-wrap: anywhere; }
.field-list span { color: var(--muted); margin-right: 6px; font-variant-numeric: tabular-nums; }
.upload-box { margin-top: 12px; border: 1px dashed #92bdb8; background: #f3faf8; padding: 16px; border-radius: 10px; justify-content: space-between; }
.upload-box > div { min-width: 0; overflow-wrap: anywhere; font-size: 14px; }
.upload-box small { display: block; font-size: 12px; color: var(--muted); margin-top: 5px; }
.excel-error { padding: 12px; color: #a12d3d; background: #fff1f3; border-radius: 9px; overflow-wrap: anywhere; }
.preview { border-color: #8bbfb7; }
.preview-scroll { margin-top: 10px; overflow: auto; }
table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 13px; line-height: 1.6; }
td, th { padding: 8px 10px; text-align: start; vertical-align: top; border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
thead th { background: #e9f4f3; color: var(--green); }
tbody th { background: #f5f8fa; }
th:first-child { position: sticky; left: 0; min-width: 76px; width: 16%; }
td { min-width: 148px; white-space: pre-wrap; }
footer { padding: 10px var(--drawer-padding); background: #fff; border-top: 1px solid var(--line); justify-content: space-between; }
.confirm { color: white; background: var(--green); border-color: var(--green); }
.confirm:hover:not(:disabled) { background: #0b504a; }
@media (max-width: 560px) {
  .excel-step, .upload-box { padding: 11px; }
  .template-button, .upload-box button { width: 100%; }
  .excel-button { padding-inline: 10px; }
}
</style>
