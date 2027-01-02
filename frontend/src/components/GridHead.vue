<template>
  <colgroup><col v-for="col in grid.columns" :key="col.id" :style="{ width: col.getSize() + 'px' }" /></colgroup>
  <thead ref="head" class="grid-head">
    <tr>
      <th v-for="(col, index) in grid.columns" :key="col.id" scope="col"
        :data-column="col.id" :class="{ moving: over === col.id, sizing: active === col.id }"
        :aria-sort="col.getIsSorted() === 'asc' ? 'ascending' : col.getIsSorted() ? 'descending' : undefined"
        @dragover="allowDrop($event, col.id)" @drop.prevent="drop(col.id)" @dragend="stopDrag">
        <div class="grid-caption">
          <button v-if="!index && !movable" type="button" class="grid-pin"
            :aria-pressed="Boolean(grid.pin)" :title="grid.pin ? '取消固定首列' : '固定首列'"
            @click="grid.setPin(grid.pin ? '' : col.id)">
            <svg viewBox="0 0 20 20" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.7">
              <path d="M5 3h10M7 3v5l-3 4h12l-3-4V3M10 12v6"/>
            </svg>
          </button>
          <component :is="col.getCanSort() ? 'button' : 'span'" class="grid-name"
            :type="col.getCanSort() ? 'button' : undefined" :draggable="movable && grid.pin !== col.id"
            :title="title(col)" @click="col.getCanSort() && col.toggleSorting()"
            @dragstart="drag($event, col.id)">
            {{ col.columnDef.header }}
            <svg v-if="col.getCanSort()" viewBox="0 0 12 16" width="12" height="16" aria-hidden="true">
              <path d="M1 7 6 1l5 6Z" :class="{ chosen: col.getIsSorted() === 'asc' }"/>
              <path d="M1 9h10l-5 6Z" :class="{ chosen: col.getIsSorted() === 'desc' }"/>
            </svg>
          </component>
        </div>
        <span class="grid-grip" role="separator" aria-orientation="vertical" tabindex="0"
          :aria-label="'调整' + col.columnDef.header + '列宽'" :aria-valuenow="col.getSize()"
          :aria-valuemin="col.columnDef.minSize" :aria-valuemax="col.columnDef.maxSize"
          title="拖动调整列宽，双击恢复；方向键微调"
          @keydown.left.prevent="grid.resize(col, col.getSize() - 12)" @keydown.right.prevent="grid.resize(col, col.getSize() + 12)"
          @keydown.home.prevent="col.resetSize()" @dblclick.prevent="col.resetSize()"
          @pointerdown.prevent="startResize($event, col)" @pointermove="resize($event, col)"
          @lostpointercapture="active = ''" />
      </th>
    </tr>
  </thead>
</template>

<script setup>
import { ref, watch } from 'vue'
const props = defineProps({ grid: { type: Object, required: true }, movable: Boolean })
const head = ref(null)
watch(() => props.grid.sort, () => {
  const viewport = head.value?.closest('table')?.parentElement
  if (viewport) viewport.scrollTop = 0
})
const active = ref(''), over = ref('')
let from = '', startX, startSize, scale
function title(col) {
  const next = { asc: '升序', desc: '降序', false: '取消排序' }[col.getNextSortingOrder()]
  const sort = col.getCanSort() ? '点击' + next : ''
  return [col.columnDef.header, sort, props.movable && props.grid.pin !== col.id && '拖动调序'].filter(Boolean).join(' · ')
}
function startResize(e, col) {
  if (e.button !== 0 || !e.isPrimary) return
  e.currentTarget.setPointerCapture(e.pointerId)
  active.value = col.id
  startX = e.clientX
  startSize = col.getSize()
  const th = e.currentTarget.parentElement
  scale = th.getBoundingClientRect().width / th.offsetWidth || 1
}
function resize(e, col) {
  if (active.value === col.id && e.currentTarget.hasPointerCapture(e.pointerId)) {
    props.grid.resize(col, startSize + (e.clientX - startX) / scale)
  }
}
function drag(e, id) {
  from = id
  e.dataTransfer.effectAllowed = 'move'
  e.dataTransfer.setData('text/plain', id)
}
function allowDrop(e, id) {
  if (!from || id === props.grid.pin || id === from) return
  e.preventDefault()
  over.value = id
}
function drop(id) {
  if (from) props.grid.move(from, id)
  stopDrag()
}
function stopDrag() { from = over.value = '' }
</script>

<style>
table.business-grid {
  table-layout: fixed;
  border-collapse: separate;
  border-spacing: 0;
  min-width: var(--grid-width) !important;
  width: 100%;
  --grid-line: #dce5ef;
  --grid-paper: #f3f7fb;
  --grid-ink: #314c65;
  --grid-accent: #036a77;
}
.business-grid .grid-head th {
  position: sticky; top: 0; z-index: 3; background: var(--grid-paper); color: var(--grid-ink);
  font-size: 13px; line-height: 1.38; font-weight: 700; padding: 0; text-align: center;
  border-bottom: 1px solid var(--grid-line);
}
.business-grid .grid-head :is(th[aria-sort], th.moving, th.sizing) {
  color: var(--grid-accent); box-shadow: inset 0 -2px var(--grid-accent);
  background: color-mix(in srgb, var(--grid-accent) 9%, var(--grid-paper));
}
.business-grid .grid-caption { display: flex; justify-content: center; align-items: center; padding: 0 9px; }
.business-grid .grid-head :is(.grid-name, .grid-pin) {
  appearance: none; display: inline-flex; justify-content: center; align-items: center; gap: 4px;
  font: inherit; background: none; color: inherit; box-shadow: none; transform: none;
  min-height: 42px; height: auto; border: 0; padding: 4px 0; white-space: normal; overflow-wrap: anywhere;
  width: auto; min-width: 0; border-radius: 4px; text-align: center;
}
.business-grid .grid-head .grid-name { flex: 1; }
.business-grid .grid-head .grid-pin { opacity: .6; padding-right: 4px; flex-shrink: 0; }
.business-grid .grid-head button { cursor: pointer; }
.business-grid .grid-head :is(button:hover, .grid-pin[aria-pressed=true]) { color: var(--grid-accent); opacity: 1; }
.grid-head .grid-name svg { flex-shrink: 0; fill: currentColor; }
.grid-head .grid-name path:not(.chosen) { opacity: .28; }
.grid-head .grid-grip {
  position: absolute; inset: 0 0 0 auto; width: 9px; cursor: col-resize;
  touch-action: none; user-select: none; background: linear-gradient(var(--grid-line) 0 0) center / 1px 46% no-repeat;
}
.grid-head .grid-grip:is(:hover, :focus-visible), .grid-head .sizing .grid-grip {
  background: linear-gradient(var(--grid-accent) 0 0) center / 3px 80% no-repeat;
}
.business-grid[data-pinned] .grid-head th:first-child { z-index: 5; left: 0; }
.business-grid[data-pinned] tbody > tr:not(.record-continuation) > :first-child:not([colspan]) {
  position: sticky; left: 0; z-index: 2; background: var(--grid-frozen, white);
  box-shadow: 1px 0 var(--grid-line), 5px 0 9px -6px #19385855;
}
.business-grid[data-density=compact] tbody tr > td { padding-block: 5px; font-size: 13px; }
.business-grid tbody > tr > td { overflow-wrap: anywhere; white-space: normal; }
table.station-table.business-grid .grid-head th:last-child {
  right: 0; z-index: 4; box-shadow: -5px 0 9px -8px #64748b;
}
@media (min-width: 769px) {
  :is(.table-scroll, .desktop-table, .directory-table-wrap, .table-wrap):has(> .business-grid) { max-height: 72dvh; overflow: auto; }
}
@media (max-width: 850px) {
  table.business-grid[data-stack="850"] { min-width: 0 !important; }
  table.business-grid[data-stack="850"] :is(.grid-head, colgroup) { display: none; }
}
@media (max-width: 700px) {
  table.business-grid[data-stack="700"] { min-width: 0 !important; }
  table.business-grid[data-stack="700"] :is(.grid-head, colgroup) { display: none; }
}
@media (max-width: 850px) {
  table.business-grid[data-pinned][data-stack] tbody > tr:not(.record-continuation) > :first-child:not([colspan]) {
    position: static; background: transparent; box-shadow: none;
  }
}
.business-grid tbody > tr:hover { --grid-frozen: #ecf5fa; }
.business-grid[data-pinned] tbody > tr.issue-audit-approved { --grid-frozen: #f0fdf4; }
.business-grid[data-pinned] tbody > tr.issue-audit-rejected { --grid-frozen: #fef2f2; }
@media (max-width: 768px) {
  .grid-head .grid-grip { width: 14px; }
  .business-grid .grid-caption { padding-inline: 13px; }
}
</style>
