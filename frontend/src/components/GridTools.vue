<template>
  <InspectionButton v-if="!mobile" type="button" kind="layout" @click="dialog.showModal()">
    表格布局
  </InspectionButton>
  <div v-else class="grid-mobile-sort">
    <select aria-label="排序字段" :value="grid.sort?.id || ''" @change="grid.setSort($event.target.value)">
      <option value="">默认排序</option>
      <option v-for="col in sortable" :key="col.id" :value="col.id">{{ col.columnDef.header }}</option>
    </select>
    <button v-if="grid.sort" type="button" @click="grid.setSort(grid.sort.id, !grid.sort.desc)">
      {{ grid.sort.desc ? '↓ 降序' : '↑ 升序' }}
    </button>
  </div>
  <dialog v-if="!mobile" ref="dialog" class="grid-layout" aria-label="表格布局" @click.self="dialog.close()">
    <div class="grid-window">
      <header><strong>表格布局</strong><button type="button" @click="dialog.close()" aria-label="关闭表格布局">×</button></header>
      <p>点击带箭头的列名切换升序、降序和默认顺序。拖动列名换序，拖动分隔线调宽，双击恢复列宽。布局按账号保存在此浏览器。</p>
      <div class="grid-order">
        <label>行高<select v-model="density"><option value="normal">标准</option><option value="compact">紧凑</option></select></label>
        <label>固定在左侧<select :value="grid.pin" @change="grid.setPin($event.target.value)">
          <option value="">不固定</option>
          <option v-for="col in grid.columns" :key="col.id" :value="col.id">{{ col.columnDef.header }}</option>
        </select></label>
      </div>
      <div class="grid-fields">
        <div v-for="(col, i) in grid.columns" :key="col.id">
          <span>{{ col.columnDef.header }}</span>
          <small>{{ col.getSize() }} px</small>
          <button type="button" :aria-label="col.columnDef.header + '前移'" :disabled="i <= (grid.pin ? 1 : 0)"
            @click="grid.move(col.id, grid.columns[i-1].id)">前移</button>
          <button type="button" :aria-label="col.columnDef.header + '后移'" :disabled="col.id === grid.pin || i === grid.columns.length - 1"
            @click="grid.move(col.id, grid.columns[i+1].id)">后移</button>
        </div>
      </div>
      <footer><button type="button" @click="grid.reset()">恢复默认布局</button>
        <button type="button" class="done" @click="dialog.close()">完成</button></footer>
    </div>
  </dialog>
</template>

<script setup>
import { computed, ref } from 'vue'
import InspectionButton from './InspectionButton.vue'
const props = defineProps({ grid: { type: Object, required: true }, mobile: Boolean })
const dialog = ref(null)
const density = computed({
  get: () => props.grid.density,
  set: value => props.grid.setDensity(value)
})
const sortable = computed(() => props.grid.columns.filter(col => col.getCanSort()))
</script>

<style scoped>
.grid-layout { margin: auto; padding: 0; width: min(460px, 95vw); border: 0; border-radius: 18px; color: #19324a; box-shadow: 0 18px 80px #0f24384d; }
.grid-layout::backdrop { background: #0e233a70; }
.grid-window { display: flex; flex-direction: column; max-height: 85dvh; gap: 14px; padding: 20px; text-align: left; }
header, footer, .grid-order, .grid-mobile-sort { display: flex; align-items: center; justify-content: space-between; gap: 8px; }
header strong { font-size: 18px; }
p { color: #50687e; margin: 0; font-size: 13px; line-height: 1.6; }
.grid-order label { flex: 1; display: grid; gap: 5px; font-size: 13px; font-weight: 700; }
.grid-fields { overflow-y: auto; min-height: 0; overscroll-behavior: contain; }
.grid-fields div { display: grid; grid-template-columns: 1fr auto auto auto; align-items: center; gap: 8px; padding: 7px 4px; border-bottom: 1px solid #e3ebf1; font-size: 13px; }
.grid-fields small { color: #65768b; font-variant-numeric: tabular-nums; }
.grid-window :is(select,button), .grid-mobile-sort :is(select,button) {
  width: auto; min-width: 0; min-height: 32px; font: inherit; font-size: 13px; padding: 5px 10px;
  color: #145465; background: #f6fafc; border: 1px solid #cbdde5; border-radius: 8px; cursor: pointer;
}
.grid-window button:disabled { opacity: .4; cursor: default; }
.grid-window button.done { background: #076b72; color: white; padding-inline: 24px; }
.grid-mobile-sort { justify-content: flex-end; margin: 8px 0; }
.grid-mobile-sort :is(select,button) { min-height: 38px; }
</style>
