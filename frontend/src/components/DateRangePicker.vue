<template>
  <div class="date-range-picker">
    <ElConfigProvider :locale="zhCn">
      <ElPopover v-model:visible="open" trigger="click" placement="bottom-start" :persistent="false"
        width="min(348px, calc(100vw - 24px))" popper-class="inspection-calendar" @before-enter="begin">
        <template #reference>
          <button type="button" class="date-range-trigger" :class="{ filled: hasValue }" :aria-expanded="open"
            :aria-label="ariaLabel + '：' + displayText" @keydown.esc="open = false">
            <svg viewBox="0 0 24 24" aria-hidden="true">
              <rect x="3" y="5" width="18" height="16" rx="3"/><path d="M7 3v4m10-4v4M3 10h18"/>
            </svg>
            <span>{{ displayText }}</span>
          </button>
        </template>
        <div class="calendar-body" @keydown.esc.stop="open = false">
          <div class="shortcuts">
            <button v-for="(name, index) in ['今天', '近7天', '本月', '上月']" :key="name" type="button"
              @click="shortcut(index)">{{ name }}</button>
          </div>
          <div class="boundaries">
            <div v-for="(name, index) in ['开始日期', '结束日期']" :key="name" :class="{ active: end === index }">
              <button type="button" :aria-pressed="end === index" :aria-label="name + (draft[index] || '不限')"
                @click="end = index">{{ draft[index] || name }}</button>
              <button v-if="draft[index]" type="button" :aria-label="'清空' + name" @click="draft[index] = ''; end = index">×</button>
            </div>
          </div>
          <ElDatePickerPanel :key="end" type="date" :model-value="draft[end] || null" value-format="YYYY-MM-DD"
            :default-value="startMonth" :cell-class-name="highlight" @update:model-value="choose" />
          <footer>
            <button type="button" @click="apply('', '')">清空</button>
            <button type="button" @click="open = false">取消</button>
            <button class="confirm" type="button" @click="apply(...draft)">确定</button>
          </footer>
        </div>
      </ElPopover>
    </ElConfigProvider>
    <button v-if="hasValue" type="button" class="clear" aria-label="清空日期范围" @click="apply('', '')">×</button>
  </div>
</template>

<script setup>
import { computed, ref } from 'vue'
import { ElConfigProvider, ElDatePickerPanel, ElPopover } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import 'element-plus/es/components/date-picker/style/css'
import 'element-plus/es/components/popover/style/css'

const props = defineProps({
  dateFrom: { type: String, default: '' },
  dateTo: { type: String, default: '' },
  placeholder: { type: String, default: '选择日期范围' },
  ariaLabel: { type: String, default: '选择日期范围' },
})
const emit = defineEmits(['update:dateFrom', 'update:dateTo', 'change'])
const open = ref(false)
const draft = ref(['', ''])
const end = ref(0)
const hasValue = computed(() => Boolean(props.dateFrom || props.dateTo))
const displayText = computed(() => {
  const { dateFrom: a, dateTo: b } = props
  if (a && b) return a === b ? a : a + ' 至 ' + b
  return a ? a + ' 起' : b ? '截至 ' + b : props.placeholder
})
const startMonth = computed(() => {
  const value = draft.value[0] || draft.value[1]
  return value ? new Date(value + 'T00:00:00') : new Date()
})

function begin() {
  draft.value = [props.dateFrom, props.dateTo]
  end.value = 0
}
function localDate(date) {
  return [date.getFullYear(), date.getMonth() + 1, date.getDate()].map(n => String(n).padStart(2, '0')).join('-')
}
function highlight(date) {
  const day = localDate(date)
  const [a, b] = draft.value
  if (day === a || day === b) return 'endpoint'
  return a && b && ((a < day && day < b) || (b < day && day < a)) ? 'between' : ''
}
function choose(value) {
  draft.value[end.value] = value || ''
  end.value = 1 - end.value
}
function shortcut(index) {
  const now = new Date()
  const year = now.getFullYear(), month = now.getMonth()
  const from = [now, new Date(year, month, now.getDate() - 6), new Date(year, month, 1), new Date(year, month - 1, 1)][index]
  const to = index === 3 ? new Date(year, month, 0) : now
  apply(localDate(from), localDate(to))
}
function apply(a, b) {
  const [dateFrom, dateTo] = a && b && a > b ? [b, a] : [a, b]
  emit('update:dateFrom', dateFrom)
  emit('update:dateTo', dateTo)
  emit('change', { dateFrom, dateTo })
  open.value = false
}
</script>

<style scoped>
.date-range-picker { position: relative; min-width: 0; width: 100%; }
.date-range-picker button, .calendar-body button { border: 0; background: transparent; font: inherit; cursor: pointer; color: inherit; }
.date-range-picker .date-range-trigger {
  display: flex; align-items: center; justify-content: flex-start; text-align: left; gap: 7px;
  width: 100%; min-height: 44px; padding: 8px 11px; color: #78899e;
  background: white; border: 1px solid #cbd9e7; border-radius: 11px; font-size: 14px;
}
.date-range-trigger:hover, .date-range-trigger[aria-expanded="true"] { border-color: #158f91; }
.date-range-trigger svg { width: 16px; flex: none; fill: none; stroke: #47718b; stroke-width: 1.7; }
.date-range-picker .filled { color: #183950; padding-right: 30px; font-weight: 600; }
.date-range-picker .clear { position: absolute; top: 50%; transform: translateY(-50%); right: 2px; width: 30px; height: 36px; color: #63768c; }
.calendar-body { --el-color-primary: #087e80; color: #23455f; font-size: 14px; }
.calendar-body :deep(.el-date-picker) { width: 100%; border: 0; box-shadow: none; }
.calendar-body :deep(.el-picker-panel__content) { width: auto; margin: 0; }
.calendar-body :deep(.el-date-table .between) { background: #e5f6f6; }
.calendar-body :deep(.el-date-table .endpoint .el-date-table-cell__text) { background: #087e80; color: white; }
.shortcuts, .boundaries, .calendar-body footer, .boundaries div { display: flex; gap: 6px; }
.calendar-body button { padding: 0 6px; min-height: 36px; border-radius: 8px; }
.shortcuts button, .boundaries div { flex: 1; background: #f1f6fb; border-radius: 8px; }
.boundaries { margin-top: 8px; }
.boundaries div { gap: 0; background: white; border: 1px solid #cbd9e7; }
.boundaries button:first-child { flex: 1; font-size: 13px; font-weight: 600; }
.boundaries .active, .shortcuts button:hover { border-color: #087e80; color: #006367; background: #e7f7f6; }
.calendar-body footer { border-top: 1px solid #e2ebf2; padding-top: 8px; margin-top: 6px; }
.calendar-body footer button { padding-inline: 14px; }
.calendar-body footer button:first-child { margin-right: auto; }
.calendar-body .confirm { background: #087e80; color: white; }
:global(.inspection-calendar.el-popper) { max-height: calc(100dvh - 24px); overflow-y: auto; overscroll-behavior: contain; }
</style>
