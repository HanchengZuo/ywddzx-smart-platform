<template>
  <div class="coverage">
    <button class="launch" type="button" :disabled="busy || !items" aria-haspopup="dialog" @click="modal.showModal()">
      <span class="title">
        <svg viewBox="0 0 24 24" aria-hidden="true"><path d="m8 15-1 1a4 4 0 0 1-6-6l4-4a4 4 0 0 1 6 0M16 9l1-1a4 4 0 0 1 6 6l-4 4a4 4 0 0 1-6 0M13 2v2m5-1-2 2m-5 17v-2m-5 1 2-2"/></svg>
        未绑定外部规范 <b>{{ items?.length ?? '—' }}</b>
      </span>
      <span v-if="items" class="counts">启用中 <strong>{{ activeCount }}</strong>　停用或未启用 <strong>{{ items.length - activeCount }}</strong></span>
      <span class="open-label">查看清单 <span aria-hidden="true">›</span></span>
    </button>

    <dialog ref="modal" aria-labelledby="unbound-title" @close="showDetail = false">
      <div class="shell" :class="{ inspecting: showDetail }">
        <header>
          <div>
            <h2 id="unbound-title">未绑定外部规范 <span>{{ items?.length }}</span></h2>
            <p>统计全部检查表版本。仅关联已封存内部规范的 ID 仍算已绑定。</p>
          </div>
          <button type="button" class="close" aria-label="关闭未绑定清单" @click="modal.close()">×</button>
        </header>
        <div class="filters">
          <label>检查表
            <select v-model="tableId" @change="versionId = ''">
              <option value="">全部检查表</option>
              <option v-for="[id, name] in tables" :key="id" :value="id">{{ name }}</option>
            </select>
          </label>
          <label>所属版本
            <select v-model="versionId">
              <option value="">全部版本</option>
              <option v-for="[id, row] in versions" :key="id" :value="id">
                {{ tableId ? '' : row.inspection_table_name + ' · ' }}{{ version(row) }}
              </option>
            </select>
          </label>
          <label class="search">搜索规范
            <input v-model.trim="query" type="search" placeholder="外部 ID、检查表、版本或原文" />
          </label>
          <button type="button" @click="reset">重置</button>
        </div>
        <div class="status" role="group" aria-label="外部规范状态">
          <button v-for="tab in tabs" :key="tab.key" type="button" :aria-pressed="scope === tab.key" @click="scope = tab.key">
            {{ tab.label }} <b>{{ tab.count }}</b>
          </button>
        </div>
        <div v-if="current" class="panes">
          <section class="list" aria-label="未绑定外部规范列表">
            <div ref="scroll" class="rows">
              <button v-for="row in pageItems" :key="row.external_standard_id" type="button" class="record"
                :aria-current="row === current" @click="select(row)">
                <span class="line"><b>{{ row.external_standard_id }}</b>
                  <span class="state" :class="{ inactive: !row.is_active }">{{ state(row) }}</span>
                </span>
                <strong>{{ row.inspection_table_name }}</strong>
                <span class="version">{{ version(row) }}</span>
                <span class="preview">{{ row.preview }}</span>
              </button>
            </div>
            <StandardPager v-model="page" :count="matches.length" :size="pageSize" />
          </section>
          <section :key="current.external_standard_id" class="detail" aria-label="原始规范详情">
            <button class="back" type="button" @click="showDetail = false">‹ 返回清单</button>
            <div class="detail-head">
              <div class="line">
                <h3>外部规范 ID {{ current.external_standard_id }}</h3>
                <span class="state" :class="{ inactive: !current.is_active }">{{ state(current) }}</span>
              </div>
              <strong>{{ current.inspection_table_name }}</strong>
              <p>{{ version(current) }}</p>
            </div>
            <div class="original">
              <h4>原始规范详情</h4>
              <dl>
                <div v-for="(field, i) in current.original_fields" :key="i">
                  <dt>{{ field.label }}</dt>
                  <dd>{{ field.value == null || field.value === '' ? '未填写' : field.value }}</dd>
                </div>
              </dl>
              <p v-if="!current.original_fields.length">未记录原始字段。</p>
            </div>
            <footer v-if="manage">
              <button v-if="current.is_active" type="button" class="create" @click="create">新建内部规范并带入此 ID</button>
              <span v-else>该外部规范当前不可用，仅供查阅。</span>
            </footer>
          </section>
        </div>
        <div v-else class="empty" role="status">
          {{ items?.length ? '没有符合条件的未绑定规范' : '全部外部规范均已绑定' }}
          <button v-if="items?.length" type="button" @click="reset">清空筛选</button>
        </div>
      </div>
    </dialog>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import StandardPager from '../views/management/StandardPager.vue'

const props = defineProps({ items: Array, manage: Boolean, busy: Boolean })
const emit = defineEmits(['create'])
const modal = ref(null)
const scroll = ref(null)
const tableId = ref('')
const versionId = ref('')
const query = ref('')
const scope = ref('all')
const page = ref(1)
const pageSize = 20
const selected = ref(null)
const showDetail = ref(false)

function version(row) {
  return [row.version_number ? 'V' + row.version_number : '版本未记录', row.version_name].filter(Boolean).join(' · ')
}

function state(row) {
  if (row.is_active) return '启用中'
  const reasons = []
  if (row.table_active === false) reasons.push('检查表停用')
  if (row.version_number !== row.active_version_number) {
    reasons.push(row.active_version_number && row.version_number < row.active_version_number ? '历史版本' : '版本未启用')
  }
  if (row.standard_enabled === false) reasons.push('规范停用')
  return reasons.join(' · ') || '未启用'
}

const activeCount = computed(() => props.items?.filter(item => item.is_active).length || 0)
const rows = computed(() => (props.items || []).map(item => {
  const values = item.original_fields.map(f => f.value).filter(v => v != null && v !== '')
  const preview = values.join(' · ')
  const search = [item.external_standard_id, item.inspection_table_name, version(item), preview,
    ...item.original_fields.map(field => field.label)].join(' ').toLowerCase()
  return { ...item, preview, search }
}))
const tables = computed(() => new Map(rows.value.map(row => [row.inspection_table_id, row.inspection_table_name])))
const byTable = computed(() => rows.value.filter(row => !tableId.value || tableId.value === row.inspection_table_id))
const versions = computed(() => new Map(byTable.value.map(row => [row.checklist_version_id, row])))
const filtered = computed(() => {
  const text = query.value.toLowerCase()
  return byTable.value.filter(row => (!versionId.value || row.checklist_version_id === versionId.value)
    && (!text || row.search.includes(text)))
})
const tabs = computed(() => {
  const total = filtered.value.length
  const active = filtered.value.filter(row => row.is_active).length
  return [
    { key: 'all', label: '全部', count: total },
    { key: 'active', label: '启用中', count: active },
    { key: 'off', label: '停用或未启用', count: total - active }
  ]
})
const matches = computed(() => filtered.value.filter(row =>
  scope.value === 'all' || Boolean(row.is_active) === (scope.value === 'active')
))
const pageItems = computed(() => matches.value.slice((page.value - 1) * pageSize, page.value * pageSize))
const current = computed(() => pageItems.value.find(row => row.external_standard_id === selected.value) || pageItems.value[0])

watch([tableId, versionId, query, scope], () => { page.value = 1 })
watch(rows, () => {
  if (!tables.value.has(tableId.value)) tableId.value = ''
  if (!versions.value.has(versionId.value)) versionId.value = ''
  page.value = Math.min(page.value, Math.ceil(matches.value.length / pageSize) || 1)
})
watch(pageItems, () => {
  selected.value = null
  showDetail.value = false
  if (scroll.value) scroll.value.scrollTop = 0
})

function select(row) {
  selected.value = row.external_standard_id
  showDetail.value = true
}
function reset() {
  tableId.value = versionId.value = query.value = ''
  page.value = 1
  scope.value = 'all'
}
function create() {
  if (!props.manage || !current.value?.is_active) return
  modal.value.close()
  emit('create', current.value)
}
</script>

<style scoped>
.coverage {
  --ink: #142e46;
  --muted: #576e84;
  --edge: #d9e5ec;
  --teal: #08756e;
  color: var(--ink);
  border-bottom: 1px solid var(--edge);
}
.coverage * { box-sizing: border-box; }
button, select, input {
  min-width: 0;
  font: inherit;
  border: 1px solid var(--edge);
  border-radius: 9px;
  background: white;
  color: var(--ink);
  padding: 0 12px;
  height: 38px;
}
button, select { cursor: pointer; }
button { font-weight: 600; }
button:disabled { opacity: .6; cursor: default; }
button:hover:not(:disabled) { border-color: #88c7bd; background: #f2fbf9; }
:is(button, input, select):focus-visible { outline: 2px solid #168e88; outline-offset: -2px; }
.launch, .title, .open-label, header, .line, .status, .empty, footer { display: flex; align-items: center; gap: 10px; }
.launch {
  width: 100%;
  padding: 11px 22px;
  background: #f8fbfd;
  height: auto;
  gap: 18px;
  border: 0;
  border-radius: 0;
  flex-wrap: wrap;
}
.title svg { width: 18px; height: 18px; stroke: var(--teal); stroke-width: 1.7; stroke-linecap: round; fill: none; }
.title b, h2 span { padding: 3px 9px; color: #945119; background: #fff0d9; border-radius: 7px; font-size: 13px; }
.counts { font-size: 13px; color: var(--muted); font-weight: 400; border-left: 1px solid var(--edge); padding-left: 18px; }
.open-label { margin-left: auto; font-size: 13px; color: var(--teal); }
.open-label span { font-size: 19px; line-height: 1; }
dialog {
  width: min(1170px, 96vw);
  height: min(890px, 92dvh);
  max-width: 100%;
  max-height: 100%;
  overflow: hidden;
  border: 0;
  border-radius: 18px;
  padding: 0;
  color: var(--ink);
  box-shadow: 0 24px 100px #12274342;
}
dialog::backdrop { background: #0c203466; backdrop-filter: blur(3px); }
.shell { height: 100%; display: flex; flex-direction: column; font-size: 14px; overflow-wrap: anywhere; }
h2, h3, h4, p, dl, dd { margin: 0; }
header {
  justify-content: space-between;
  padding: 18px 22px;
  border-bottom: 1px solid var(--edge);
  background: linear-gradient(115deg, #e1f7f1, #eef6ff);
}
h2 { font-size: 20px; }
h2 span { vertical-align: middle; }
p, footer { font-size: 13px; color: var(--muted); line-height: 1.6; }
p { margin-top: 6px; }
.close { font-size: 22px; flex: none; width: 38px; padding: 0; }
.filters { display: grid; grid-template-columns: 1fr 1fr 1.25fr auto; gap: 12px; align-items: end; padding: 16px 22px; }
label { display: grid; gap: 5px; min-width: 0; font-weight: 600; font-size: 13px; color: var(--muted); }
select, input { width: 100%; text-overflow: ellipsis; background: #fbfdff; font-size: 14px; font-weight: 400; }
.status { padding: 0 22px 14px; flex-wrap: wrap; }
.status button { border-radius: 8px; height: 34px; color: var(--muted); font-size: 13px; }
.status b { margin-left: 4px; font-variant-numeric: tabular-nums; }
.status [aria-pressed=true] { border-color: #96d0c6; background: #e9f8f5; color: var(--teal); }
.panes {
  display: grid;
  grid-template-columns: minmax(315px, 36%) minmax(0,1fr);
  grid-template-rows: minmax(0,1fr);
  flex: 1;
  min-height: 0;
  gap: 14px;
  padding: 16px;
  background: #f3f7fa;
  border-top: 1px solid var(--edge);
}
.list, .detail {
  background: white;
  border: 1px solid var(--edge);
  border-radius: 13px;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
}
.rows, .original { flex: 1; min-height: 0; overflow: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.rows { padding: 7px; }
nav { padding: 10px 0; border-top: 1px solid var(--edge); }
.record {
  display: grid;
  width: 100%;
  height: auto;
  text-align: left;
  gap: 6px;
  font-weight: 400;
  padding: 12px;
  border-color: transparent;
}
.record + .record { margin-top: 4px; }
.record[aria-current=true] { border-color: #98d4c9; background: #effaf7; box-shadow: inset 3px 0 var(--teal); }
.line { justify-content: space-between; flex-wrap: wrap; gap: 6px; }
.line b { font-size: 17px; color: var(--teal); font-variant-numeric: tabular-nums; }
.state { color: #097064; background: #dbf4eb; font-size: 12px; font-weight: 600; padding: 3px 7px; border-radius: 6px; }
.inactive { color: #80501d; background: #fff1dc; }
.version, .preview { font-size: 13px; color: var(--muted); }
.preview { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; line-height: 1.6; }
.detail-head { padding: 18px 22px; background: #fbfdff; border-bottom: 1px solid var(--edge); }
h3 { font-size: 19px; }
.detail-head strong { display: block; margin-top: 12px; font-size: 15px; }
.original { padding: 18px 22px; }
h4 { color: var(--teal); margin-bottom: 6px; font-size: 15px; }
dl div { display: grid; grid-template-columns: minmax(100px, 21%) minmax(0, 1fr); gap: 16px; padding: 11px 0; line-height: 1.8; }
dl div + div { border-top: 1px solid #eaf0f5; }
dt { color: var(--muted); }
dd { white-space: pre-wrap; }
footer { justify-content: flex-end; padding: 12px 20px; border-top: 1px solid var(--edge); }
.create { color: white; border-color: var(--teal); background: var(--teal); }
.create:hover:not(:disabled) { background: #065a55; }
.empty { flex: 1; justify-content: center; color: var(--muted); }
.back { display: none; }
@media (max-width: 760px) {
  .launch { gap: 7px; padding: 10px 14px; }
  .counts { order: 1; width: 100%; text-align: left; padding-left: 28px; border: 0; }
  dialog { width: 100%; height: 100dvh; border-radius: 0; padding-bottom: env(safe-area-inset-bottom); }
  header, .detail-head, .original { padding: 12px 14px; }
  h2 { font-size: 17px; }
  .filters { grid-template-columns: minmax(0,1fr) minmax(0,1fr) auto; gap: 8px; padding: 10px; }
  .filters label:nth-child(2) { grid-column: span 2; }
  .search { grid-column: span 2; }
  select, input { font-size: 16px; padding: 0 6px; }
  .status { padding: 0 10px 10px; gap: 4px; }
  .status button { padding: 0 4px; flex: 1 0 auto; font-size: 12px; }
  .panes { grid-template-columns: minmax(0,1fr); padding: 6px; }
  .shell:not(.inspecting) .detail, .inspecting :is(.filters, .status, .list) { display: none; }
  .back { display: block; flex: none; color: var(--teal); border: 0; align-self: flex-start; }
  dl div { grid-template-columns: minmax(0,1fr); gap: 2px; }
  dt { font-size: 13px; }
  footer .create { width: 100%; }
}
</style>
