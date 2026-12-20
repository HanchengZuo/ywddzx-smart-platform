<template>
  <aside class="permission-category-sidebar">
    <div class="permission-nav-head">
      <strong>菜单权限</strong>
      <button v-if="!searching" type="button" @click="toggleAll">{{ expandedAll ? '全部收起' : '全部展开' }}</button>
      <span v-else>{{ groups.length }} 个菜单</span>
    </div>
    <label class="permission-search">
      <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
        <circle cx="10" cy="10" r="7" /><path d="m15 15 6 6" />
      </svg>
      <input :value="keyword" type="search" aria-label="搜索系统、菜单或权限" placeholder="搜索系统、菜单或权限"
        @input="$emit('update:keyword', $event.target.value)" />
    </label>
    <nav ref="nav" class="permission-category-nav" aria-label="菜单权限分类">
      <section v-for="section in sections" :key="section.title" :class="{ current: section.active }">
        <button class="section-toggle" type="button" :aria-expanded="isOpen(section)" :disabled="searching"
          @click="toggle(section.title, $event.currentTarget)">
          <span class="chevron" aria-hidden="true"></span>
          <strong>{{ section.title }}</strong><small>{{ section.pages.length }} 个菜单</small>
        </button>
        <div v-show="isOpen(section)" class="section-pages">
          <button v-for="page in section.pages" :key="page.path" type="button"
            class="permission-category-button" :aria-pressed="active === page.path" :aria-controls="controls"
            @click="$emit('select', page.path)">
            <span>{{ page.title }}</span>
            <small v-if="page.items.length" :class="{ enabled: page.enabled }" :title="'已开启 ' + page.enabled + ' 项，共 ' + page.items.length + ' 项'">
              {{ page.enabled }}/{{ page.items.length }}
            </small>
            <small v-else>固定</small>
          </button>
        </div>
      </section>
    </nav>
    <select v-if="groups.length" class="compact-menu" aria-label="选择系统和菜单" :value="active" :aria-controls="controls"
      @change="$emit('select', $event.target.value)">
      <optgroup v-for="section in sections" :key="section.title" :label="section.title">
        <option v-for="page in section.pages" :key="page.path" :value="page.path">
          {{ page.title }} · {{ page.items.length ? page.enabled + '/' + page.items.length : '固定' }}
        </option>
      </optgroup>
    </select>
    <p v-if="!groups.length" class="permission-empty">没有匹配的菜单</p>
    <p v-else class="permission-legend">已开启 / 权限项数 · 固定项不可调整</p>
  </aside>
</template>

<script setup>
import { computed, nextTick, ref, watch } from 'vue'
import { countEnabledPermissions } from '../utils/permissionPanel.js'
const props = defineProps({ groups: Array, permissions: Object, role: String, keyword: String, active: String, controls: String })
defineEmits(['update:keyword', 'select'])

const nav = ref(null)
const expanded = ref(new Set())
const searching = computed(() => Boolean(props.keyword.trim()))
const sections = computed(() => {
  const result = new Map()
  for (const group of props.groups) {
    if (!result.has(group.section)) result.set(group.section, { title: group.section, pages: [], active: false })
    const section = result.get(group.section)
    section.active ||= group.path === props.active
    section.pages.push({ ...group, enabled: countEnabledPermissions(group, props.permissions, props.role) })
  }
  return [...result.values()]
})
const isOpen = section => searching.value || expanded.value.has(section.title)
const expandedAll = computed(() => sections.value.every(isOpen))
async function toggle(title, button) {
  if (expanded.value.has(title)) expanded.value.delete(title)
  else {
    expanded.value.add(title)
    await nextTick()
    // Opening the last section must reveal its pages, even on short screens.
    const bounds = button.parentElement.getBoundingClientRect()
    const viewport = nav.value.getBoundingClientRect()
    const overhang = bounds.bottom - viewport.bottom
    if (overhang > 0) nav.value.scrollTop += Math.min(bounds.top - viewport.top, overhang)
  }
}
function toggleAll() {
  expanded.value = new Set(expandedAll.value ? [] : sections.value.map(section => section.title))
}
watch([() => props.active, () => props.keyword], async () => {
  const page = props.groups.find(group => group.path === props.active)
  if (page && !searching.value) expanded.value.add(page.section)
  await nextTick()
  const selected = nav.value?.querySelector('[aria-pressed="true"]')
  if (selected?.offsetHeight) selected.scrollIntoView({ block: 'nearest' })
}, { immediate: true })
</script>

<style scoped>
.permission-category-sidebar {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  height: 100%;
  padding: 12px 10px 0;
  box-sizing: border-box;
  border: 1px solid #dce4ef;
  border-radius: 14px;
  background: #fff;
}
button, input, select { font: inherit; border: 0; background: transparent; }
button { cursor: pointer; }
.permission-nav-head, .section-toggle, .permission-category-button {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
  color: #263b58;
  font-size: 13px;
}
.permission-nav-head { padding: 0 4px 10px; font-size: 14px; }
.permission-nav-head button, .permission-nav-head span { padding: 3px; color: #1d4ed8; font-size: 12px; }
.permission-search { position: relative; display: block; margin: 0 2px 10px; }
.permission-search svg { position: absolute; left: 10px; top: 11px; color: #64748b; pointer-events: none; }
.permission-search input, .compact-menu {
  box-sizing: border-box;
  width: 100%;
  min-width: 0;
  height: 38px;
  padding: 0 8px 0 32px;
  border: 1px solid #d7e0ea;
  border-radius: 9px;
  background: #f8fafc;
  font-size: 13px;
  color: #243850;
}
.permission-category-nav { flex: 1; min-height: 0; overflow: auto; overscroll-behavior: contain; scrollbar-width: thin; }
.section-toggle, .permission-category-button { width: 100%; text-align: left; border-radius: 8px; min-height: 37px; padding: 7px 9px; }
.section-toggle { gap: 10px; min-height: 40px; }
.section-toggle:disabled { cursor: default; opacity: 1; }
.section-toggle strong { flex: 1; }
.section-toggle small { font-size: 11px; color: #64748b; }
.chevron { width: 6px; height: 6px; border-right: 1.5px solid currentColor; border-bottom: 1.5px solid currentColor; transform: rotate(-45deg); }
[aria-expanded="true"] .chevron { transform: rotate(45deg) translate(-1px, -1px); }
.current .section-toggle { color: #1d4ed8; }
.section-pages { margin: 0 0 5px 12px; padding-left: 6px; border-left: 1px solid #dce4ef; }
.permission-category-button { color: #475569; line-height: 1.5; }
.permission-category-button small { flex: none; padding: 1px 6px; background: #f1f5f9; border-radius: 6px; font-size: 11px; font-variant-numeric: tabular-nums; }
.permission-category-button small.enabled { color: #11634e; background: #e3f6ee; }
button:hover:not(:disabled) { background: #f1f5f9; }
.permission-category-button[aria-pressed="true"] { background: #eaf2ff; color: #1d4ed8; font-weight: 750; box-shadow: inset 3px 0 #2563eb; }
.permission-category-button[aria-pressed="true"] small { color: #1d4ed8; background: #d7e8ff; }
:is(button, input, select):focus-visible { outline: 2px solid #2563eb; outline-offset: -2px; }
.permission-empty, .permission-legend { margin: 0; padding: 10px 2px; border-top: 1px solid #edf1f6; color: #64748b; font-size: 11px; text-align: center; }
.compact-menu { display: none; }
@media (max-width: 980px) {
  .permission-category-sidebar { height: auto; display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); align-items: center; padding: 8px; gap: 8px; }
  .permission-nav-head, .permission-category-nav, .permission-legend { display: none; }
  .permission-search { margin: 0; }
  .permission-empty { padding: 4px; border: none; }
  .compact-menu { display: block; padding: 0 6px; background: #eff6ff; color: #1d4ed8; font-weight: 650; }
}
@media (max-width: 560px) {
  .permission-category-sidebar { grid-template-columns: minmax(0, 1fr); gap: 6px; padding: 0; border: none; background: none; }
  .permission-search input { background: #fff; }
}
</style>
