<template>
  <div class="inspection-select">
    <ElSelect v-if="multiple" :id="id" ref="select" :model-value="modelValue" multiple filterable clearable
      collapse-tags collapse-tags-tooltip :reserve-keyword="false" :aria-label="label"
      :placeholder="placeholder || '搜索并多选' + label" :loading="loading" loading-text="正在加载…"
      :filter-method="filter" popper-class="inspection-options" no-match-text="无匹配选项" no-data-text="暂无选项"
      @visible-change="toggle" @update:model-value="emit('update:modelValue', $event)">
      <template v-if="groups">
        <ElOptionGroup v-for="group in visibleGroups" :key="group.label" :label="group.label">
          <ElOption v-for="option in group.options" :key="option.value" :label="option.value" :value="option.value">
            {{ option.label }}
          </ElOption>
        </ElOptionGroup>
      </template>
      <template v-else>
        <ElOption v-for="value in matches" :key="value" :label="value" :value="value" />
      </template>
      <template #footer>
        <div class="options-footer">
          <button type="button" :disabled="!modelValue.length" @click="emit('update:modelValue', [])">清空</button>
          <span>已选 {{ modelValue.length }} 项</span>
          <button type="button" @click="select.blur()">完成</button>
        </div>
      </template>
    </ElSelect>
    <ElAutocomplete v-else ref="autocomplete" :model-value="modelValue" clearable :aria-label="label"
      :placeholder="placeholder || '搜索或选择' + label" :fetch-suggestions="suggest" :debounce="100"
      popper-class="inspection-options" @focus="focused = true; emit('open')" @blur="focused = false"
      @select="emit('select', $event.value)"
      @update:model-value="emit('update:modelValue', $event)" />
    <button v-if="error" type="button" class="retry" @click="emit('retry')">筛选项加载失败，点击重试</button>
  </div>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import { ElAutocomplete, ElSelect, ElOption, ElOptionGroup } from 'element-plus'
import 'element-plus/es/components/autocomplete/style/css'
import 'element-plus/es/components/select/style/css'
import { pinyin } from 'pinyin-pro'

const props = defineProps({
  modelValue: { type: [Array, String], required: true },
  options: { type: Array, default: () => [] },
  groups: Array,
  multiple: Boolean,
  label: { type: String, required: true },
  placeholder: String,
  id: String,
  loading: Boolean,
  error: String,
})
const emit = defineEmits(['update:modelValue', 'retry', 'open', 'select'])
const query = ref('')
const autocomplete = ref(null)
const focused = ref(false)
const select = ref(null)
const normalize = text => String(text || '').normalize('NFKC').toLowerCase().replace(/[^\p{Letter}\p{Number}]+/gu, '')
function index(value) {
  const options = { toneType: 'none', separator: '', nonZh: 'consecutive' }
  return [value, pinyin(value, options), pinyin(value, { ...options, pattern: 'first' })].map(normalize)
}
const indexed = computed(() => props.options.map(value => ({ value, terms: index(value) })))
const matches = computed(() => query.value
  ? indexed.value.filter(row => row.terms.some(term => term.includes(query.value))).map(row => row.value)
  : props.options)
const visibleGroups = computed(() => {
  if (!query.value) return props.groups
  return props.groups.map(group => ({
    ...group,
    options: group.options.filter(option => index(group.label + ' ' + option.label).some(term => term.includes(query.value))),
  })).filter(group => group.options.length)
})

function filter(value) { query.value = normalize(value) }
function toggle(open) {
  filter('')
  if (open) emit('open')
}
function suggest(value, done) {
  filter(value)
  done(matches.value.map(value => ({ value })))
}
watch(() => props.options, () => {
  if (focused.value) autocomplete.value?.getData(props.modelValue)
}, { flush: 'post' })
</script>

<style scoped>
.inspection-select {
  min-width: 0; width: 100%; --el-color-primary: #087f82; --el-border-radius-base: 11px;
  --el-border-color: #cbd9e7; --el-text-color-regular: #193953; --el-text-color-placeholder: #78899e;
}
.inspection-select :deep(.el-select__wrapper), .inspection-select :deep(.el-input__wrapper) {
  min-height: 44px; box-sizing: border-box; padding-inline: 12px;
}
.inspection-select :deep(.el-autocomplete) { width: 100%; }
.inspection-select :deep(.el-tag) { background: #e8f4f8; color: #115f74; font-weight: 600; }
.retry { padding: 6px; border: 0; background: transparent; color: #a63f22; cursor: pointer; }
.options-footer { display: flex; align-items: center; justify-content: space-between; font-size: 13px; color: #526882; }
.options-footer button { color: #07676b; background: #e8f6f6; padding: 7px 13px; border-radius: 8px; border: 0; cursor: pointer; font-weight: 600; }
.options-footer button:disabled { color: #78899e; background: #f2f5f8; }
:global(.inspection-options.el-popper) { --el-color-primary: #087f82; max-width: calc(100vw - 20px); border-radius: 12px; }
:global(.inspection-options .el-select-dropdown__item), :global(.inspection-options .el-autocomplete-suggestion li) {
  min-height: 38px; height: auto; line-height: 1.5; padding-block: 9px; white-space: normal; overflow-wrap: anywhere;
}
:global(.inspection-options .el-select-group__title) { color: #224764; background: #f1f6fb; font-weight: 700; white-space: normal; }
@media (max-width: 768px) {
  .inspection-select :deep(input) { font-size: 16px; }
  .inspection-select :deep(.el-select__wrapper), .inspection-select :deep(.el-input__wrapper) { min-height: 46px; }
}
</style>
