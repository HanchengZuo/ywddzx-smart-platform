<template>
  <nav aria-label="分页">
    <span>共 {{ count }} 条</span>
    <button type="button" aria-label="上一页" :disabled="page <= 1" @click="page--">‹</button>
    <input :key="page" type="number" min="1" :max="pages" :value="page" aria-label="跳转页码"
      @keydown.enter="$event.target.blur()" @change="jump" />
    <span>/ {{ pages }}</span>
    <button type="button" aria-label="下一页" :disabled="page >= pages" @click="page++">›</button>
  </nav>
</template>

<script setup>
import { computed } from 'vue'
const props = defineProps({ count: Number, size: Number })
const page = defineModel({ type: Number, required: true })
const pages = computed(() => Math.max(1, Math.ceil(props.count / props.size)))
function jump({ target }) {
  page.value = Math.min(pages.value, Math.max(1, parseInt(target.value, 10) || page.value))
  target.value = page.value
}
</script>

<style scoped>
nav { display: flex; align-items: center; justify-content: center; gap: 8px; flex-wrap: wrap; color: #576e84; font-size: 13px; }
button, input { height: 32px; border: 1px solid #d0dfe7; background: white; color: #076961; border-radius: 8px; text-align: center; }
button { width: 34px; font-size: 20px; cursor: pointer; }
button:disabled { opacity: .45; cursor: default; }
button:hover:not(:disabled) { background: #e9f8f5; }
input { width: 54px; font: inherit; font-weight: 650; appearance: textfield; box-sizing: border-box; }
input::-webkit-inner-spin-button { appearance: none; }
</style>
