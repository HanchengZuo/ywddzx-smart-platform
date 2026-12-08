<template>
  <div ref="root" class="choice-menu" @keydown.tab="onTab" @keydown.esc="onEscape">
    <button :id="id" ref="trigger" class="choice-control" type="button" :aria-expanded="open"
      :aria-controls="id + '-options'" :aria-label="label + '：' + (selectedText || '全部')"
      :title="selectedText || label" @click="open = !open">
      <span v-if="modelValue.length" class="choice-chip">{{ modelValue[0] }}</span>
      <span v-else class="choice-placeholder">全部（可多选）</span>
      <span v-if="modelValue.length > 1" class="choice-count">+{{ modelValue.length - 1 }}</span>
      <span class="choice-arrow" aria-hidden="true"></span>
    </button>
    <div v-show="open" :id="id + '-options'" class="choice-popover">
      <div class="choice-options" role="group" :aria-label="label">
        <label v-for="option in options" :key="option" class="choice-option"
          :class="{ 'is-selected': modelValue.includes(option) }">
          <input type="checkbox" :checked="modelValue.includes(option)" @change="toggle(option)" />
          <span>{{ option }}</span>
        </label>
      </div>
      <footer class="choice-footer">
        <button type="button" :aria-disabled="!modelValue.length" @click="clear">清空</button>
        <button type="button" class="choice-done" @click="close(true)">完成</button>
      </footer>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'

const props = defineProps({
  id: { type: String, required: true },
  label: { type: String, required: true },
  options: { type: Array, required: true },
  modelValue: { type: Array, required: true },
})
const emit = defineEmits(['update:modelValue'])
const root = ref(null), trigger = ref(null), open = ref(false)
const selectedText = computed(() => props.modelValue.join('、'))

function toggle(option) {
  const values = props.modelValue
  emit('update:modelValue', values.includes(option) ? values.filter(value => value !== option) : [...values, option])
}
function clear() {
  if (props.modelValue.length) emit('update:modelValue', [])
}
function close(restoreFocus = false) {
  open.value = false
  if (restoreFocus) trigger.value?.focus()
}
function onEscape(event) {
  if (!open.value) return
  event.stopPropagation()
  close(true)
}
function onTab() {
  if (!open.value) return
  requestAnimationFrame(() => {
    if (!root.value?.contains(document.activeElement)) close()
  })
}
function onOutsideClick(event) {
  if (open.value && !root.value?.contains(event.target)) close()
}
onMounted(() => document.addEventListener('click', onOutsideClick, true))
onBeforeUnmount(() => document.removeEventListener('click', onOutsideClick, true))
</script>

<style scoped>
.choice-menu { position: relative; min-width: 0; }
.choice-control {
  box-sizing: border-box; width: 100%; height: 42px; display: flex; align-items: center; gap: 6px;
  border: 1px solid #d1d5db; border-radius: 10px; padding: 0 12px;
  background: #fff; color: #0f172a; font: inherit; font-size: 14px; cursor: pointer;
}
.choice-control[aria-expanded="true"], .choice-control:focus-visible {
  outline: none; border-color: #2563eb; box-shadow: 0 0 0 3px #2563eb1f;
}
.choice-placeholder { color: #475569; }
.choice-chip, .choice-count {
  padding: 4px 7px; border-radius: 999px; font-size: 12px; font-weight: 800; line-height: 16px;
}
.choice-chip { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; background: #e0f2fe; color: #075985; }
.choice-count { flex: none; background: #f1f5f9; color: #475569; }
.choice-arrow {
  flex: none; width: 7px; height: 7px; margin-left: auto; border-right: 1.5px solid #64748b;
  border-bottom: 1.5px solid #64748b; transform: translateY(-2px) rotate(45deg);
}
.choice-control[aria-expanded="true"] .choice-arrow { transform: translateY(2px) rotate(225deg); }
.choice-popover {
  position: absolute; z-index: 200; inset: calc(100% + 6px) 0 auto; overflow: hidden;
  border: 1px solid #dbe4ee; border-radius: 14px; background: #fff; box-shadow: 0 14px 30px #0f172a1f;
}
.choice-options { max-height: min(260px, 42dvh); overflow-y: auto; padding: 4px; }
.choice-option {
  display: flex; align-items: center; gap: 9px; min-height: 38px; padding: 6px 9px;
  border-radius: 8px; color: #0f172a; font-size: 14px; cursor: pointer;
}
.choice-option:hover, .choice-option:focus-within { background: #f1f5f9; }
.choice-option.is-selected { background: #eff6ff; }
.choice-option input { flex: none; width: 16px; height: 16px; margin: 0; accent-color: #2563eb; }
.choice-footer {
  display: flex; justify-content: space-between; gap: 8px; padding: 7px 9px;
  border-top: 1px solid #e7eef6; background: #f8fafc;
}
.choice-footer button {
  min-height: 32px; padding: 0 10px; border: 1px solid #dbe4ee; border-radius: 8px; background: #fff;
  color: #334155; font: inherit; font-size: 13px; font-weight: 700; cursor: pointer;
}
.choice-footer button[aria-disabled="true"] { color: #64748b; opacity: .65; cursor: default; }
.choice-footer .choice-done { color: #1d4ed8; border-color: #bfdbfe; background: #eff6ff; }
@media (max-width: 768px) {
  .choice-control { height: 46px; font-size: 15px; }
  .choice-popover { position: static; margin-top: 6px; }
  .choice-option { min-height: 44px; }
  .choice-footer button { min-height: 36px; }
}
</style>
