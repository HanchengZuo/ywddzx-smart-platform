<template>
  <div class="checklist-mode" role="group" aria-label="检查方式">
    <button v-for="item in choices" :key="item.value" type="button"
      :aria-pressed="modelValue === item.value" :title="item.hint" @click="select(item.value)">
      <svg v-if="item.value" viewBox="0 0 24 24" aria-hidden="true">
        <template v-if="item.value === 'offline'">
          <path d="M20 10c0 5-8 12-8 12S4 15 4 10a8 8 0 1 1 16 0Z" />
          <circle cx="12" cy="10" r="2.5" />
        </template>
        <template v-else>
          <rect x="2" y="5" width="14" height="14" rx="3" />
          <path d="m16 10 6-4v12l-6-4" />
        </template>
      </svg>
      {{ item.label }}
    </button>
  </div>
</template>

<script setup>
const props = defineProps({ modelValue: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue', 'clear-tables'])
const choices = [
  { value: '', label: '全部', hint: '不限检查方式，可查询历史版本' },
  { value: 'offline', label: '现场', hint: '现场检查表，包含历史版本' },
  { value: 'online', label: '视频', hint: '视频检查表，包含历史版本' },
]
function select(mode) {
  if (mode === props.modelValue) return
  emit('clear-tables')
  emit('update:modelValue', mode)
}
</script>

<style scoped>
.checklist-mode {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 3px;
  box-sizing: border-box;
  min-height: 44px;
  padding: 3px;
  background: #f1f5f9;
  border: 1px solid #cbd8e6;
  border-radius: 10px;
}
.checklist-mode button {
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 7px;
  color: #475569;
  background: transparent;
  font: inherit;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
}
.checklist-mode svg {
  width: 16px;
  height: 16px;
  fill: none;
  stroke: currentColor;
  stroke-width: 1.8;
  stroke-linejoin: round;
}
.checklist-mode button:hover { color: #1d4ed8; background: #e6efff; }
.checklist-mode button[aria-pressed="true"] {
  background: #fff;
  border-color: #cbd5e1;
  color: #1e3a5f;
  box-shadow: 0 1px 3px #162e5114;
}
.checklist-mode button[aria-pressed="true"]:not(:first-child) {
  color: #fff;
  background: #2563eb;
  border-color: #1d4ed8;
}
.checklist-mode button:focus-visible { outline: 2px solid #2563eb; outline-offset: 1px; }
@media (max-width: 768px) {
  .checklist-mode { min-height: 46px; }
}
</style>
