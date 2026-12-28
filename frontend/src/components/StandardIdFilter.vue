<template>
  <div class="id-entry">
    <textarea :id="id" ref="field" v-model="model" rows="1" :class="{ multiple: ids.length > 1 }"
      :placeholder="internal ? '如 CS1, CS2（支持粘贴 Excel 列）' : '如 11039, 11040（支持粘贴 Excel 列）'"
      :aria-describedby="ids.length ? id + '-hint' : undefined"
      autocomplete="off" autocorrect="off" spellcheck="false" @paste="pasteColumn"
      @blur="model = ids.join(', ')" @keydown.ctrl.enter.prevent="emit('apply')" />
    <div v-if="ids.length" :id="id + '-hint'" class="hint">
      <span role="status">已识别 {{ ids.length }} 个</span>
      <button type="button" @click="clear" :aria-label="issue ? '清空问题ID' : internal ? '清空内部规范ID' : '清空外部规范ID'">清空</button>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { splitStandardIds } from '@/utils/standardIdFilters'

defineProps({ id: { type: String, required: true }, internal: Boolean, issue: Boolean })
const emit = defineEmits(['apply'])
const model = defineModel({ type: String, default: '' })
const field = ref(null)
const ids = computed(() => splitStandardIds(model.value))

function pasteColumn(event) {
  const text = event.clipboardData?.getData('text/plain')
  if (!text) return
  const { selectionStart, selectionEnd, value } = event.target
  event.preventDefault()
  const pasted = splitStandardIds(text)
  if (!pasted.length) return
  model.value = splitStandardIds([value.slice(0, selectionStart), ...pasted, value.slice(selectionEnd)].join(',')).join(', ')
}

function clear() {
  model.value = ''
  field.value.focus()
}
</script>

<style scoped>
.id-entry { display: grid; gap: 4px; min-width: 0; container-type: inline-size; }
textarea {
  box-sizing: border-box; width: 100%; min-width: 0; height: 42px; resize: none;
  border: 1px solid #d1d5db; border-radius: 10px; padding: 10px 12px;
  background: white; color: #182d47; font: inherit; font-size: 14px; line-height: 20px;
  font-variant-numeric: tabular-nums; overflow-wrap: anywhere;
}
textarea.multiple { height: 82px; }
textarea::placeholder { font-size: clamp(12px, 5cqi, 14px); }
@container (max-width: 235px) {
  textarea:placeholder-shown { padding: 3px 8px; line-height: 17px; }
}
textarea:focus { outline: 2px solid #2563eb; outline-offset: -1px; }
.hint { display: flex; align-items: center; justify-content: space-between; min-height: 22px; color: #597087; font-size: 12px; }
.hint button { border: none; background: transparent; padding: 3px 4px; font: inherit; font-weight: 600; color: #1d55b3; cursor: pointer; }
.hint button:hover { text-decoration: underline; }
@media (max-width: 768px) {
  textarea { height: 46px; font-size: 15px; padding: 12px 8px; }
  .hint { font-size: 11px; min-height: 26px; flex-wrap: wrap; }
}
</style>
