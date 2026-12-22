<template>
  <nav class="pager" aria-label="反馈分页">
    <div class="range">
      <span aria-live="polite">{{ start }}–{{ Math.min(page * size, total) }} / 共 {{ total }} 条</span>
      <select aria-label="每页条数" :value="size" :disabled="busy" @change="emit('change', 1, Number($event.target.value))">
        <option v-for="n in sizes" :key="n" :value="n">{{ n }} 条 / 页</option>
      </select>
    </div>
    <div class="numbers">
      <button type="button" aria-label="上一页" :disabled="busy || page === 1" @click="go(page - 1)">
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m12 5-5 5 5 5"/></svg>
      </button>
      <template v-for="(n, i) in numbers" :key="n ?? 'gap' + i">
        <span v-if="!n" aria-hidden="true">…</span>
        <button v-else type="button" :aria-label="`第 ${n} 页`" :aria-current="page === n ? 'page' : undefined"
          :disabled="busy" @click="go(n)">{{ n }}</button>
      </template>
      <button type="button" aria-label="下一页" :disabled="busy || page === pages" @click="go(page + 1)">
        <svg viewBox="0 0 20 20" aria-hidden="true"><path d="m8 5 5 5-5 5"/></svg>
      </button>
    </div>
    <form class="jump" @submit.prevent="go(Number(target))">
      <label>到 <input v-model="target" aria-label="跳转页码" type="number" inputmode="numeric"
        min="1" :max="pages" :placeholder="String(page)" :disabled="busy" required /> 页</label>
      <button type="submit" :disabled="busy || !target">跳转</button>
    </form>
  </nav>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
const props = defineProps({
  page: Number, size: Number, pages: Number, total: Number, sizes: Array, busy: Boolean,
})
const emit = defineEmits(['change'])
const start = computed(() => (props.page - 1) * props.size + 1)
const target = ref('')
watch([() => props.page, () => props.size, () => props.pages], () => { target.value = '' })

const numbers = computed(() => {
  const { page, pages } = props
  if (pages <= 7) return Array.from({ length: pages }, (_, i) => i + 1)
  if (page <= 4) return [1, 2, 3, 4, 5, null, pages]
  if (page >= pages - 3) return [1, null, pages - 4, pages - 3, pages - 2, pages - 1, pages]
  return [1, null, page - 1, page, page + 1, null, pages]
})

function go(n) {
  if (!Number.isInteger(n) || n < 1 || n > props.pages || props.busy) return
  target.value = ''
  if (n !== props.page) emit('change', n, props.size)
}
</script>

<style scoped>
.pager, .range, .numbers, .jump, label { display: flex; align-items: center; gap: 8px; }
.pager {
  position: sticky; bottom: 0; z-index: 2; justify-content: space-between; flex-wrap: wrap;
  padding: 13px var(--gutter); border-top: 1px solid var(--line);
  border-radius: 0 0 17px 17px; background: #fff; color: var(--muted); font-size: 13px;
  box-shadow: 0 -6px 18px #0f33500b, 0 25px 0 var(--bg-app, #eef3f8); font-variant-numeric: tabular-nums;
}
.numbers { gap: 4px; }
.numbers span { text-align: center; min-width: 22px; }
button, select, input {
  background: white; border: 1px solid var(--line); color: var(--ink);
  border-radius: 8px; height: 34px; padding: 0 8px; font: inherit;
}
button { min-width: 34px; display: inline-grid; place-items: center; font-weight: 600; }
.numbers button { border-color: transparent; }
.jump button { background: #edf7f6; color: var(--teal); border-color: #bbdeda; }
@media (hover: hover) {
  button:hover:not(:disabled) { background: #edf7f6; color: var(--teal); border-color: #bbdeda; }
}
.numbers button[aria-current], .numbers button[aria-current]:hover { background: var(--teal); color: white; border-color: var(--teal); }
.numbers svg { width: 18px; fill: none; stroke: currentColor; stroke-width: 1.8; }
input { width: 52px; text-align: center; appearance: textfield; }
input::-webkit-inner-spin-button, input::-webkit-outer-spin-button { appearance: none; margin: 0; }
@container feedback (max-width: 850px) {
  .pager { display: grid; grid-template-columns: 1fr auto; row-gap: 10px; }
  .numbers { grid-area: 1 / 1 / 2 / -1; justify-content: center; }
  .range { flex-wrap: wrap; }
}
@container feedback (max-width: 550px) {
  .pager { padding: 8px 10px; row-gap: 6px; }
  .range span { display: none; }
  .numbers { justify-content: space-between; gap: 1px; }
  .numbers > * { flex: 1; max-width: 42px; }
  .numbers button { min-width: 0; height: 36px; padding: 0 2px; }
  .numbers span { min-width: 0; flex: .55; }
  input { font-size: 16px; }
  select { padding-inline: 4px; }
  .jump, label { gap: 4px; }
}
@media (max-height: 550px) {
  .pager { position: static; }
}
</style>
