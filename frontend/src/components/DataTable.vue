<template>
  <table v-bind="grid.attrs">
    <GridHead :grid="grid" />
    <slot :rows="grid.rows" />
  </table>
</template>

<script setup>
import { watch } from 'vue'
import GridHead from './GridHead.vue'
import { useDataGrid } from '../composables/useDataGrid'
const props = defineProps({
  name: { type: String, required: true },
  items: Array, fields: { type: Array, required: true },
  sortQuery: Object, page: Number, size: Number, remote: Boolean, pin: Boolean
})
const emit = defineEmits(['sort', 'update:page'])
const grid = useDataGrid({
  key: props.name, items: () => props.items, fields: () => props.fields,
  page: () => props.page, size: () => props.size, remote: props.remote,
  pin: props.pin ? props.fields[0][0] : '',
  onSort() {
    if (props.size) emit('update:page', 1)
    emit('sort', grid.query)
  }
})
watch(() => props.sortQuery, query => {
  if (query) grid.syncSort(query)
}, { immediate: true })
</script>
