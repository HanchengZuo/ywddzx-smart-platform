<template>
  <InspectionFilterSelect :key="mode" multiple label="检查表及版本" :model-value="modelValue"
    :placeholder="mode ? modeLabel + '检查表 · 全部版本' : '选择检查表及版本'"
    :groups="groups" :loading="loading" :error="error" @retry="load"
    @update:model-value="emit('update:modelValue', $event)" />
</template>

<script setup>
import { computed, onMounted, ref } from 'vue'
import InspectionFilterSelect from './InspectionFilterSelect.vue'
import axios from 'axios'
const props = defineProps({
  modelValue: { type: Array, default: () => [] },
  options: { type: Array, default: () => [] },
  scope: { type: String, default: 'issues' },
  mode: { type: String, default: '' },
})
const emit = defineEmits(['update:modelValue'])
const rows = ref([]), loading = ref(false), error = ref('')
const modeLabel = computed(() => props.mode === 'offline' ? '现场' : '视频')
const groups = computed(() => rows.value.filter(t =>
  (!props.mode || t.checklist_mode === props.mode) &&
  (!props.options.length || props.options.includes(t.table_name))
).map(table => ({
  label: table.table_name,
  options: [
    { label: '全部版本', value: table.table_name },
    ...(table.versions || []).map(v => ({
      value: table.table_name + ' · v' + v.version_number,
      label: 'v' + v.version_number + ' · ' + v.version_name + (v.is_active ? '（启用）' : '（历史 / 停用）'),
    })),
  ],
})))

async function load() {
  loading.value = true; error.value = ''
  try { rows.value = (await axios.get('/api/inspection-tables', { params: { user_id: localStorage.getItem('user_id'), scope: props.scope, include_inactive: 1 } })).data }
  catch { error.value = '版本目录加载失败。' }
  finally { loading.value = false }
}
onMounted(load)
</script>
