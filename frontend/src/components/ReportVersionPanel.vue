<template>
  <section class="edition-panel" aria-label="检查表版本匹配">
    <div class="edition-bar">
      <div class="edition-title">
        <strong>检查表版本</strong>
        <span :class="{ warn: blocked }" role="status">{{ status }}</span>
      </div>
      <div class="edition-actions">
        <label v-if="state?.profiles.length">
          <span>版本选择</span>
          <select aria-label="检查表版本组合" :value="modelValue" :disabled="busy" @change="$emit('update:modelValue', $event.target.value)">
            <option value="">自动匹配{{ detected ? ' · ' + formatProfile(detected) : '本期问题' }}</option>
            <option v-for="item in state.profiles" :key="item.key" :value="item.key">
              {{ formatProfile(item) }} · {{ item.config_key ? '已配置' : '未配置' }}{{ item.active ? '（当前）' : '' }}
            </option>
          </select>
        </label>
        <button type="button" :disabled="busy" @click="$emit('refresh')">重新匹配</button>
      </div>
    </div>
    <p v-if="error" class="edition-alert" role="alert">{{ error }}</p>
    <template v-else-if="state">
      <div class="edition-grid">
        <article v-for="table in shownTables" :key="table.name" :class="{ mixed: table.usage.length > 1 }">
          <header>
            <strong>{{ table.name }}</strong>
            <small>{{ table.enabled ? '当前启用' : '整表停用' }} {{ label(table.active) }}</small>
          </header>
          <div v-for="row in table.usage" :key="row.version_id" class="edition-row">
            <b>{{ label(row) }}</b>
            <span>{{ row.version_name || '版本待核实' }}</span>
            <strong>{{ row.count }} 条</strong>
            <time>{{ row.first }}{{ row.last === row.first ? '' : ' 至 ' + row.last }}</time>
          </div>
          <div v-if="table.omitted" class="edition-row">本期无问题，不参与匹配</div>
          <div v-else-if="!table.usage.length" class="edition-row">
            <b>{{ label(table.active) }}</b><span>本期无问题，按当前版本匹配</span>
          </div>
          <details v-if="bindings[table.name]">
            <summary>{{ unavailable ? '已有配置绑定' : '配置绑定' }} {{ label(bindings[table.name]) }} · {{ bindings[table.name].fields.length }} 个字段</summary>
            <p>{{ bindings[table.name].fields.join('、') }}</p>
          </details>
        </article>
      </div>
      <p v-if="unavailable" class="edition-alert" role="alert">
        {{ formatProfile(selected) }} 尚未配置专属面板，不能生成报告。历史成稿仍可查看和导出。
      </p>
      <p v-else-if="blocked" class="edition-alert" role="alert">
        暂不能生成报告。{{ state.reason || '所选配置与本期问题版本不符，请切回自动匹配或更改日期。' }}
        {{ modelValue ? '当前仅查看所选配置。' : '' }}历史成稿仍可查看和导出。
      </p>
      <p v-else-if="selected?.config_key === 'non_oil-v1' && state.tables.some(t => t.omitted)" class="edition-note">
        团购表已停用且本期无团购问题。现场 V1 与团购 V1 + 现场 V1 共用同一套专属配置。
      </p>
      <p v-else-if="!state.active_key" class="edition-note">
        当前版本组合尚无适配配置。本期问题对应历史版本，可以使用历史配置生成。
      </p>
      <p class="edition-help">按本期已审核通过的问题逐表识别，先于手动筛选和剔除。不同检查表的版本号可以不同，同一张表不能跨版本。</p>
    </template>
  </section>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  state: Object,
  modelValue: String,
  error: String,
  busy: Boolean,
})
defineEmits(['update:modelValue', 'refresh'])
const detected = computed(() => props.state?.profiles.find(item => item.key === props.state.detected_key))
const selected = computed(() => props.modelValue
  ? props.state?.profiles.find(item => item.key === props.modelValue) : detected.value)
const unavailable = computed(() => selected.value && !selected.value.config_key)
const bindings = computed(() => {
  const profile = unavailable.value ? props.state.profiles.find(item => item.config_key) : selected.value
  return Object.fromEntries((profile?.bindings || []).map(item => [item.table_name, item]))
})
const shownTables = computed(() => props.state.tables.filter(t => !t.omitted ||
  selected.value?.bindings.some(item => item.table_name === t.name)))
const blocked = computed(() => Boolean(props.error || (props.state &&
  (!selected.value?.config_key || selected.value.config_key !== detected.value?.config_key))))
const status = computed(() => {
  if (props.error) return '未匹配'
  if (!props.state) return '正在识别'
  if (unavailable.value) return '未配置'
  if (props.state.tables.some(t => t.usage.length > 1)) return '跨版本'
  if (blocked.value) return props.modelValue ? '查看其他配置' : '无适配配置'
  return detected.value.active ? '已匹配当前配置' : '已匹配历史配置'
})
const label = row => row?.version_number ? 'V' + row.version_number : '未知'
const formatProfile = item => item.bindings.map(b => {
  const suffix = b.table_name.match(/（(.+)）$/)?.[1]
  return (suffix || b.table_name) + ' ' + label(b)
}).join(' + ')
</script>

<style scoped>
.edition-panel {
  padding: 18px 24px;
  border-bottom: 1px solid #d4e1eb;
  color: #1b354c;
  background: #fbfdff;
  font-size: 14px;
  line-height: 1.55;
}
.edition-bar, .edition-title, .edition-actions, .edition-actions label, article header, .edition-row {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
}
.edition-bar, article header { justify-content: space-between; }
.edition-title strong { font-size: 16px; }
.edition-title span, .edition-row b {
  padding: 2px 8px;
  border-radius: 5px;
  background: #dcf3ef;
  color: #08695f;
  font-size: 13px;
  font-weight: 700;
}
.edition-actions, .edition-actions label { min-width: 0; color: #455f76; font-weight: 600; }
.edition-actions select, .edition-actions button {
  min-height: 36px;
  min-width: 0;
  max-width: 100%;
  padding: 5px 10px;
  border-radius: 7px;
  color: #174b73;
  border: 1px solid #a0bbd0;
  background: white;
  font: inherit;
  cursor: pointer;
}
.edition-actions button { background: #edf5fc; white-space: nowrap; }
.edition-actions button:hover { border-color: #477fa9; }
.edition-actions :disabled { opacity: .6; cursor: wait; }
.edition-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 390px), 1fr));
  gap: 12px;
  margin-top: 12px;
}
article {
  padding: 12px 15px;
  border: 1px solid #d2e0eb;
  border-left: 3px solid #438ba5;
  border-radius: 8px;
  background: white;
}
article.mixed { border-left-color: #d4882a; }
.edition-row { margin-top: 9px; font-variant-numeric: tabular-nums; }
.edition-row span, article small, time, .edition-help, details p { color: #50667a; font-size: 13px; }
time { margin-left: auto; }
details { margin-top: 9px; font-size: 13px; }
summary { color: #215e90; cursor: pointer; }
.edition-panel p { margin: 10px 0 0; }
.edition-alert, .edition-note { border-radius: 7px; padding: 9px 12px; }
.edition-alert, .edition-title .warn, .mixed b { background: #fff2db; color: #894609; }
.edition-note { background: #e9f4ff; color: #264f73; }
@media (max-width: 680px) {
  .edition-panel { padding: 14px; }
  .edition-actions { width: 100%; }
  .edition-actions label { flex: 1; }
  .edition-actions label span { display: none; }
  .edition-actions select { width: 100%; }
  time { flex-basis: 100%; }
}
</style>
