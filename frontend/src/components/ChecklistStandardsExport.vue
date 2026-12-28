<template>
  <button class="export-trigger" type="button" aria-haspopup="dialog" :disabled="loading || !groups.size" @click="open">
    <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v12m-5-5 5 5 5-5M4 15v5h16v-5" /></svg>
    导出外部规范
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="export-dialog" aria-labelledby="standards-export-title"
      @cancel="busy && $event.preventDefault()" @close="opened = false" @click.self="close">
      <section v-if="opened">
        <header>
          <div>
            <h2 id="standards-export-title">导出外部规范</h2>
            <p>可跨表勾选多个版本，每个版本单独生成一张 Excel 工作表，包含该版全部规范。</p>
          </div>
          <button class="close" type="button" aria-label="关闭" :disabled="busy" @click="close">×</button>
        </header>
        <div class="toolbar">
          <input v-model.trim="keyword" type="search" placeholder="查找检查表或版本" aria-label="查找检查表或版本" />
          <div class="shortcuts">
            <button type="button" :disabled="busy" @click="chooseActive">仅选启用版</button>
            <button type="button" :disabled="busy" @click="chooseAll">全部版本</button>
            <button type="button" :disabled="busy || !selection.size" @click="selection.clear()">清空</button>
          </div>
        </div>
        <div class="catalog">
          <div v-for="group in visibleGroups" :key="group.id" class="group">
            <label class="table-name">
              <input type="checkbox" :disabled="busy || !group.available.length"
                :indeterminate="group.count > 0 && group.count < group.available.length"
                :checked="group.count > 0 && group.count === group.available.length"
                @change="toggleTable(group, $event.target.checked)" />
              <strong>{{ group.name }}</strong>
            </label>
            <div class="versions">
              <label v-for="v in group.versions" :key="v.version_id" class="edition"
                :class="{ chosen: selection.has(v.version_id), empty: !v.standard_count }">
                <input type="checkbox" :disabled="busy || !v.standard_count" :value="v.version_id"
                  v-model="selection" :aria-label="group.name + ' v' + v.version_number + ' ' + v.version_name" />
                <span class="version-name"><b>v{{ v.version_number }}</b> {{ v.version_name }}</span>
                <span class="state" :class="{ live: v.is_active }">{{ v.table_active === false ? '整表已停用' : v.is_active ? '当前启用' : '未启用' }}</span>
                <span class="count">{{ v.standard_count ? v.standard_count + ' 条' : '暂无规范' }}</span>
              </label>
            </div>
          </div>
          <p v-if="!visibleGroups.length" class="no-match">没有匹配的检查表或版本</p>
        </div>
        <p v-if="error" class="error" role="alert">{{ error }}</p>
        <footer>
          <div aria-live="polite">
            <strong>已选 {{ selectedTables }} 张检查表 · {{ selected.length }} 个版本</strong>
            <p>{{ selectedRows }} 条外部规范，生成 {{ selected.length }} 张工作表</p>
          </div>
          <button class="download" type="button" :disabled="busy || !selected.length" @click="download">
            {{ busy ? '正在生成…' : '导出 Excel' }}
          </button>
        </footer>
      </section>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, nextTick, ref } from 'vue'
import { downloadStandardFile } from '@/utils/standardDownload'

const props = defineProps({ groups: { type: Map, required: true }, loading: Boolean })
const emit = defineEmits(['exported'])
const dialog = ref(null)
const opened = ref(false)
const busy = ref(false)
const error = ref('')
const keyword = ref('')
const selection = ref(new Set())
const catalog = computed(() => Array.from(props.groups, ([id, versions]) => ({
  id, name: versions[0].table_name, versions, available: versions.filter(v => v.standard_count > 0)
})))
const visibleGroups = computed(() => {
  const query = keyword.value.toLowerCase()
  return catalog.value.filter(g => g.versions.some(v =>
    `${g.name} v${v.version_number} ${v.version_name}`.toLowerCase().includes(query)
  )).map(g => ({ ...g, count: g.available.filter(v => selection.value.has(v.version_id)).length }))
})
const available = computed(() => catalog.value.flatMap(g => g.available))
const selected = computed(() => available.value.filter(v => selection.value.has(v.version_id)))
const selectedTables = computed(() => new Set(selected.value.map(v => v.logical_table_id)).size)
const selectedRows = computed(() => selected.value.reduce((n, v) => n + Number(v.standard_count), 0))

function chooseActive() {
  keyword.value = ''
  selection.value = new Set(available.value.filter(v => v.is_active).map(v => v.version_id))
}
function chooseAll() {
  keyword.value = ''
  selection.value = new Set(available.value.map(v => v.version_id))
}
function toggleTable(group, checked) {
  for (const v of group.available) {
    if (checked) selection.value.add(v.version_id)
    else selection.value.delete(v.version_id)
  }
}
async function open() {
  error.value = ''
  keyword.value = ''
  opened.value = true
  await nextTick()
  dialog.value.showModal()
}
function close() {
  if (busy.value) return
  dialog.value.close()
}
async function download() {
  if (busy.value || !selected.value.length) return
  error.value = ''
  busy.value = true
  try {
    const headers = await downloadStandardFile({
      method: 'post', url: '/api/inspection-table-originals/external-standards/export',
      data: { version_ids: selected.value.map(v => v.version_id) }
    }, '检查表外部规范.xlsx')
    emit('exported', `已导出 ${selected.value.length} 个版本，共 ${headers['x-external-standard-count'] || selectedRows.value} 条外部规范。`)
  } catch (err) {
    error.value = err.message
  } finally {
    busy.value = false
  }
  if (!error.value) close()
}
</script>

<style scoped>
.export-trigger, .export-dialog { --teal: #0c7168; --line: #dbe5ec; --quiet: #586d80; }
.export-trigger, .export-dialog button {
  border-radius: 10px; border: 1px solid var(--line); font: inherit; font-size: 14px;
  line-height: 1.4; font-weight: 700; white-space: nowrap; cursor: pointer;
}
.export-trigger, .export-dialog .download {
  padding: 10px 17px; background: linear-gradient(125deg,#0d8174,#07636b);
  border-color: #086968; color: white; box-shadow: 0 4px 10px #0f766e20;
}
.export-trigger { display: inline-flex; align-items: center; justify-content: center; gap: 8px; }
.export-trigger svg { width: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; stroke-linecap: round; stroke-linejoin: round; }
button:not(:disabled):hover { filter: brightness(.94); }
button:disabled { cursor: not-allowed; opacity: .5; }
:global(body:has(.export-dialog[open])) { overflow: hidden; }
.export-dialog {
  width: min(890px, calc(100vw - 32px)); max-width: none; max-height: none;
  margin: auto; padding: 0; border: 0; border-radius: 22px; color: #162d43;
  box-shadow: 0 26px 90px #14284142; font-size: 14px;
}
.export-dialog::backdrop { background: #0b213b80; backdrop-filter: blur(3px); }
section { display: flex; flex-direction: column; max-height: min(86dvh, 820px); }
header, footer, .toolbar, .shortcuts, .table-name, .edition {
  display: flex; align-items: center; gap: 10px;
}
header, footer, .toolbar { justify-content: space-between; padding: 18px 24px; }
header { background: linear-gradient(115deg,#e6f7f2,#f6faff 82%); }
h2 { margin: 0; font-size: 21px; }
p { margin: 5px 0 0; color: var(--quiet); line-height: 1.5; font-size: 13px; }
.export-dialog .close { width: 34px; height: 34px; flex: none; background: #ffffffc9; font-size: 20px; color: #486079; }
.toolbar { padding-block: 13px; border-bottom: 1px solid var(--line); }
input[type=search] {
  min-width: 0; flex: 1; max-width: 340px; padding: 9px 12px; border: 1px solid #cbdbe5;
  background: #f8fafc; border-radius: 10px; color: inherit; font: inherit;
}
.shortcuts button { padding: 7px 12px; color: #285373; background: #f5f9fd; font-size: 13px; }
.shortcuts button:first-child { background: #edf9f6; border-color: #c2e5de; color: var(--teal); }
.catalog { overflow: auto; overscroll-behavior: contain; padding: 0 18px; }
.group {
  display: grid; grid-template-columns: minmax(210px, 37%) 1fr; align-items: start;
  gap: 12px; padding: 9px 0; border-bottom: 1px solid #e6edf3;
}
.group:last-child { border-bottom: 0; }
input[type=checkbox] { flex: none; width: 16px; height: 16px; margin: 0; accent-color: var(--teal); cursor: pointer; }
label { cursor: pointer; }
.table-name { min-height: 40px; padding-left: 6px; font-size: 14px; }
.versions { display: grid; gap: 5px; min-width: 0; }
.edition { min-height: 40px; padding: 5px 12px; border: 1px solid transparent; border-radius: 9px; background: #f6f9fc; }
.edition:not(.empty):hover { border-color: #93c9c1; }
.edition.chosen { background: #edf9f6; border-color: #a6dcd1; }
.empty, .empty input { opacity: .65; cursor: not-allowed; }
.version-name { flex: 1; overflow-wrap: anywhere; }
.version-name b { margin-right: 5px; color: #235076; }
.state { flex: none; background: #e6ecf2; color: var(--quiet); font-size: 12px; padding: 3px 7px; border-radius: 6px; }
.state.live { background: #d2f2e4; color: #12624b; }
.count { min-width: 54px; text-align: right; color: var(--quiet); font-size: 13px; font-variant-numeric: tabular-nums; }
.no-match { text-align: center; padding: 32px; }
.error { padding: 10px 24px; margin: 0; background: #fff1f1; color: #a82525; }
footer { border-top: 1px solid var(--line); box-shadow: 0 -4px 16px #12395508; }
footer strong { color: var(--teal); }
@media (max-width: 720px) {
  .export-trigger { width: 100%; }
  .export-dialog { width: calc(100vw - 16px); border-radius: 16px; }
  section { max-height: 94dvh; }
  header, footer, .toolbar { padding: 12px 14px; }
  .toolbar { flex-direction: column; align-items: stretch; }
  input[type=search] { max-width: none; font-size: 16px; }
  .shortcuts { gap: 6px; }
  .shortcuts button { flex: auto; padding-inline: 5px; }
  .catalog { padding: 0 12px; }
  .group { grid-template-columns: 1fr; gap: 4px; }
  .table-name { min-height: 32px; }
  .edition { padding: 6px; gap: 6px; font-size: 13px; }
  .count { min-width: 38px; font-size: 12px; }
  .export-dialog .download { padding-inline: 11px; }
  footer { font-size: 13px; }
}
</style>
