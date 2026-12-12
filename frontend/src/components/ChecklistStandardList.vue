<template>
  <ul class="standard-catalog" aria-label="外部规范清单">
    <li v-for="row in rows" :key="row.item.standard_id" class="standard-record"
      :class="{ expanded: expandedId === row.item.standard_id }">
      <div class="record-bar">
        <button class="record-summary" type="button" :aria-expanded="expandedId === row.item.standard_id"
          :aria-controls="detailId(row.item)" @click="toggle(row.item.standard_id)">
          <span class="record-identity">
            <span class="record-id-label">外部规范ID</span>
            <strong>{{ row.item.standard_id }}</strong>
            <span v-if="!$slots.actions || row.status.key === 'historical'" :class="['record-state', row.status.key]">
              {{ row.status.label }}
            </span>
          </span>
          <span class="record-text">
            <strong>{{ row.preview?.value || '暂无已填字段' }}</strong>
            <small v-if="row.context">{{ row.context.label }}：{{ row.context.value }}</small>
          </span>
          <span class="record-disclosure">
            {{ expandedId === row.item.standard_id ? '收起' : '详情' }}
            <span class="record-chevron" aria-hidden="true"></span>
          </span>
        </button>
        <div v-if="$slots.actions" class="record-actions">
          <slot name="actions" :item="row.item" />
        </div>
      </div>
      <div v-show="expandedId === row.item.standard_id" :id="detailId(row.item)" class="record-detail">
        <dl v-if="expandedId === row.item.standard_id" class="record-fields">
          <div v-for="field in row.details" :key="field.key" :class="{ wide: field.wide }">
            <dt>{{ field.label }}</dt>
            <dd>{{ field.value || '—' }}</dd>
          </div>
        </dl>
        <p class="record-created">创建时间：{{ row.item.created_at || '未记录' }}</p>
      </div>
    </li>
  </ul>
</template>

<script setup>
import { computed, ref, useId, watch } from 'vue'
import { presentChecklistStandard } from '../utils/checklistStandardDisplay'

const props = defineProps({
  items: { type: Array, required: true },
  fields: { type: Array, required: true },
})
const catalogId = useId()
const expandedId = ref(null)
const rows = computed(() => props.items.map((item) => presentChecklistStandard(item, props.fields)))
const detailId = (item) => `${catalogId}-standard-${item.standard_id}`
const toggle = (id) => { expandedId.value = expandedId.value === id ? null : id }

watch(() => props.items, (items) => {
  if (!items.some((item) => item.standard_id === expandedId.value)) expandedId.value = null
})
</script>

<style scoped>
.standard-catalog {
  --record-border: #dde8ef;
  --record-ink: #183449;
  --record-muted: #52687a;
  display: grid;
  gap: 8px;
  margin: 0;
  padding: 0;
  list-style: none;
  container-type: inline-size;
}
.standard-record {
  min-width: 0;
  background: #fff;
  border: 1px solid var(--record-border);
  border-radius: 13px;
}
.standard-record:hover { border-color: #b6d4df; }
.standard-record.expanded { border-color: #a2cbd8; }
.record-bar { display: flex; align-items: center; gap: 6px; padding-inline: 4px 10px; }
.record-summary {
  display: flex;
  flex: 1;
  align-items: center;
  gap: 14px;
  min-width: 0;
  min-height: 65px;
  padding: 10px;
  border: 0;
  border-radius: 10px;
  background: transparent;
  color: var(--record-ink);
  text-align: left;
  font: inherit;
  cursor: pointer;
}
.record-summary:focus-visible { outline: 2px solid #0e7490; outline-offset: -1px; }
.record-identity {
  display: flex;
  flex: 0 0 102px;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 6px;
}
.record-id-label { width: 100%; color: var(--record-muted); font-size: 11px; }
.record-identity strong { color: #0e7490; font-size: 16px; font-variant-numeric: tabular-nums; }
.record-state {
  padding: 2px 6px;
  border-radius: 999px;
  background: #edf2f6;
  color: #475569;
  font-size: 11px;
  font-weight: 700;
  white-space: nowrap;
}
.record-state.enabled { color: #176448; background: #e9f7f0; }
.record-state.historical { color: #815719; background: #fff4dd; }
.record-text { display: grid; flex: 1; gap: 4px; min-width: 0; }
.record-text strong, .record-text small {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.record-text strong { font-size: 14px; }
.record-text small { color: var(--record-muted); font-size: 12px; }
.record-disclosure { display: inline-flex; align-items: center; gap: 6px; color: #0e7490; font-size: 12px; white-space: nowrap; }
.record-chevron {
  width: 6px;
  height: 6px;
  border: solid currentColor;
  border-width: 0 1.5px 1.5px 0;
  transform: translateY(-1px) rotate(45deg);
}
.expanded .record-chevron { transform: translateY(2px) rotate(225deg); }
.record-actions { display: flex; flex: none; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 6px; }
.record-detail {
  padding: 14px;
  border-top: 1px solid var(--record-border);
  border-radius: 0 0 12px 12px;
  background: #f4f8fa;
}
.record-fields { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 8px; margin: 0; }
.record-fields > div { min-width: 0; padding: 9px 12px; border: 1px solid #e4edf2; border-radius: 8px; background: #fff; }
.record-fields .wide { grid-column: 1 / -1; }
.record-fields dt { margin-bottom: 4px; color: var(--record-muted); font-size: 12px; font-weight: 800; overflow-wrap: anywhere; }
.record-fields dd { margin: 0; color: var(--record-ink); font-size: 14px; line-height: 1.65; white-space: pre-wrap; overflow-wrap: anywhere; }
.record-created { margin: 10px 0 0; color: var(--record-muted); font-size: 12px; }
@container (max-width: 620px) {
  .record-bar:has(.record-actions) { flex-wrap: wrap; gap: 0; padding: 3px 10px 8px; }
  .record-bar:has(.record-actions) .record-summary { flex-basis: 100%; padding-inline: 4px; }
  .record-actions { width: 100%; }
}
@container (max-width: 390px) {
  .record-bar:has(.record-actions) { padding-block: 2px 6px; }
  .record-summary {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto;
    min-height: 0;
    gap: 5px 8px;
    padding: 6px 8px;
  }
  .record-id-label { width: auto; margin-inline-end: 4px; }
  .record-text { grid-column: 1; gap: 2px; }
  .record-disclosure { grid-area: 1 / 2 / 3; }
  .record-detail { padding: 10px; }
  .record-fields { grid-template-columns: 1fr; }
}
</style>
