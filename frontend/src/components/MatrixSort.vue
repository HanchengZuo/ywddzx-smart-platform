<template>
  <button class="matrix-order" type="button" :title="column.columnDef.header + '：点击切换排序'"
    @click="column.toggleSorting()">
    <slot>{{ column.columnDef.header }}</slot>
    <span aria-hidden="true">{{ column.getIsSorted() === 'asc' ? '↑' : column.getIsSorted() ? '↓' : '↕' }}</span>
  </button>
</template>
<script setup>
defineProps({ column: { type: Object, required: true } })
</script>
<style scoped>
button.matrix-order {
  display: inline-flex; align-items: center; gap: 2px; justify-content: center; cursor: pointer;
  background: transparent; border: none; min-height: 28px; padding: 0; color: inherit; font: inherit;
}
.matrix-order span { opacity: .55; }
.matrix-order:hover span, [aria-sort] .matrix-order span { opacity: 1; }
</style>
