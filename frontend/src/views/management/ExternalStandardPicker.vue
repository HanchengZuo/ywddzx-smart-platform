<template>
  <div class="binding">
    <div class="switcher">
      <button type="button" :aria-pressed="!showReview" @click="showReview = false">查找外部规范</button>
      <button type="button" :aria-pressed="showReview" @click="showReview = true">已选 {{ links.length }} · 待解除 {{ removed.length }}</button>
    </div>
    <section class="candidates" :class="{ hidden: showReview }">
      <div class="tools">
        <select v-model="table" aria-label="按检查表筛选">
          <option value="">全部检查表</option>
          <option v-for="[id, name] in tables" :key="id" :value="id">{{ name }}</option>
        </select>
        <input v-model.trim="keyword" type="search" aria-label="搜索外部规范" placeholder="搜 ID、内容或共用的内部规范 ID" />
        <select v-model="scope" aria-label="按关联情况筛选">
          <option value="">全部关联情况</option>
          <option value="free">尚未关联</option>
          <option value="shared">其他规范已用</option>
          <option value="selected">本条已选</option>
        </select>
      </div>
      <div class="bar">
        <span>候选规范 · 每页 {{ size }} 条</span>
        <button type="button" :disabled="!available.length" @click="add(available)">选中本页 {{ available.length }} 条</button>
      </div>
      <div ref="list" class="scroll">
        <article v-for="item in visible" :key="item.external_standard_id" :class="{ chosen: selected.has(key(item)) }">
          <label>
            <input type="checkbox" :checked="selected.has(key(item))" :aria-label="'关联外部规范 ' + key(item)"
              @change="selected.has(key(item)) ? remove(item) : add([item])" />
            <span>
              <span class="line">
                <b>{{ standardNumber(key(item)) }}</b>{{ item.inspection_table_name }}
                <small v-if="item.version_number">V{{ item.version_number }}</small>
                <em v-if="item.is_active === false || item.standard_enabled === false">未启用</em>
              </span>
              <span class="preview">{{ item.register_display_text || item.standard_detail_text || '暂无规范内容' }}</span>
            </span>
          </label>
          <div class="info">
            <span v-if="peers(item).length" class="shared">其他关联：{{ peers(item).map(row => row.internal_standard_id).join('、') }}</span>
            <span v-else>{{ original.has(key(item)) ? '仅关联本条' : '尚未关联' }}</span>
            <details>
              <summary>详情与关联</summary>
              <p>{{ item.standard_detail_text || '暂无外部规范详情' }}</p>
              <p v-for="peer in peers(item)" :key="peer.id"><b>{{ peer.internal_standard_id }}</b> · {{ peer.content }}</p>
            </details>
          </div>
        </article>
        <div v-if="!matches.length" class="empty">没有符合条件的外部规范
          <button type="button" @click="clear">重置筛选</button>
        </div>
      </div>
      <StandardPager v-model="page" :count="matches.length" :size="size" />
    </section>

    <section class="review" :class="{ hidden: !showReview }">
      <div class="review-head">
        <strong>已选外部规范 · {{ links.length }}</strong>
        <span aria-live="polite">新增 {{ added }}　待解除 {{ removed.length }}</span>
      </div>
      <p>仅修改当前内部规范，其他共用关系不受影响。保存后生效。
        <button v-if="added || removed.length" type="button" @click="restore">还原关联</button>
      </p>
      <div class="scroll">
        <div v-if="removed.length" class="removed">
          <div v-for="item in removed" :key="key(item)" class="line">
            <s>{{ standardNumber(key(item)) }} · {{ item.inspection_table_name }}</s>
            <button type="button" @click="add([item])">撤销解除</button>
          </div>
        </div>
        <div v-for="item in chosenItems" :key="key(item)" class="linked">
          <div class="line">
            <b>{{ standardNumber(key(item)) }}</b><small v-if="!original.has(key(item))">新增</small>
            <small v-if="peers(item).length">与 {{ peers(item).length }} 条共用</small>
            <button type="button" :aria-label="'移除 ' + key(item)" @click="remove(item)">移除</button>
          </div>
          <details>
            <summary>{{ item.inspection_table_name || '检查表信息缺失' }}</summary>
            <p>{{ item.standard_detail_text || '暂无规范详情' }}</p>
            <p v-for="peer in peers(item)" :key="peer.id"><b>{{ peer.internal_standard_id }}</b> · {{ peer.content }}</p>
          </details>
        </div>
        <div v-if="!links.length" class="empty">请至少选择一条外部规范</div>
      </div>
    </section>
  </div>
</template>

<script setup>
import { standardNumber } from '../../utils/standardNumber.js'
import { computed, ref, watch } from 'vue'
import StandardPager from './StandardPager.vue'

const props = defineProps({
  items: { type: Array, required: true },
  current: Object
})
const links = defineModel({ type: Array, required: true })
const keyword = ref('')
const table = ref('')
const scope = ref('')
const showReview = ref(false)
const page = ref(1)
const size = 20
const list = ref(null)
const key = item => String(item.external_standard_id)
const peers = item => (item.linked_internals || []).filter(row => row.id !== props.current?.id)
const tables = computed(() => new Map(props.items.map(item => [item.inspection_table_id, item.inspection_table_name])))
const index = computed(() => new Map(props.items.map(item => [key(item), item])))
const original = computed(() => new Map((props.current?.linked_externals || []).map(item => [key(item), item])))
const selected = computed(() => new Set(links.value.map(key)))
const chosenItems = computed(() => links.value.map(link => index.value.get(key(link)) || original.value.get(key(link)) || link))
const added = computed(() => links.value.filter(item => !original.value.has(key(item))).length)
const removed = computed(() => [...original.value.values()].filter(item => !selected.value.has(key(item))))
const matches = computed(() => {
  const query = keyword.value.toLowerCase()
  return props.items.filter(item => {
    if (table.value && table.value !== item.inspection_table_id) return false
    if (scope.value === 'free' && item.linked_internals?.length) return false
    if (scope.value === 'shared' && !peers(item).length) return false
    if (scope.value === 'selected' && !selected.value.has(key(item))) return false
    return !query || [standardNumber(key(item)), item.inspection_table_name, item.standard_detail_text, item.linked_internal_standard_id]
      .join(' ').toLowerCase().includes(query)
  })
})
const visible = computed(() => matches.value.slice((page.value - 1) * size, page.value * size))
const available = computed(() => visible.value.filter(item => !selected.value.has(key(item))))

watch([keyword, table, scope], () => { page.value = 1 })
watch(matches, () => { page.value = Math.min(page.value, Math.ceil(matches.value.length / size) || 1) })
watch([keyword, table, scope, page], () => { list.value.scrollTop = 0 })

function clear() {
  keyword.value = table.value = scope.value = ''
}
function toLink(item) {
  return {
    external_standard_id: item.external_standard_id,
    external_inspection_table_id: item.inspection_table_id ?? item.external_inspection_table_id
  }
}
function restore() {
  if (window.confirm('还原到打开时的关联？本次新增和解除的关联将撤销，正文与标签不变。')) {
    links.value = [...original.value.values()].map(toLink)
  }
}
function add(items) {
  links.value = [...links.value, ...items.map(toLink)]
}
function remove(item) {
  links.value = links.value.filter(link => key(link) !== key(item))
}
</script>

<style scoped>
.binding {
  display: grid;
  grid-template-columns: minmax(0, 1.8fr) minmax(290px, 1fr);
  gap: 16px;
  min-height: 0;
  flex: 1;
  padding: 16px 20px;
  background: #f4f8fb;
}
section {
  display: flex;
  flex-direction: column;
  min-height: 0;
  padding: 14px;
  border-radius: 14px;
  border: 1px solid var(--edge);
  background: white;
}
.scroll { overflow: auto; min-height: 0; flex: 1; scrollbar-width: thin; overscroll-behavior: contain; }
nav { padding-top: 10px; }
button, input, select { font: inherit; color: inherit; }
select, input[type=search] {
  border-radius: 9px;
  background: #f8fafc;
  border: 1px solid #cfdfe8;
  padding: 0 8px;
  height: 38px;
  min-width: 0;
  text-overflow: ellipsis;
}
button { background: none; border: none; color: var(--teal); font-weight: 600; padding: 5px 0; flex-shrink: 0; }
button, select, summary, label, input[type=checkbox] { cursor: pointer; }
button:disabled { opacity: .5; cursor: default; }
button:hover:not(:disabled), summary:hover { text-decoration: underline; }
.tools { display: grid; gap: 8px; grid-template-columns: 1fr 1.35fr auto; }
.bar, .review-head, .line, label { display: flex; gap: 8px; align-items: center; }
.bar, .review-head { justify-content: space-between; font-size: 13px; color: var(--muted); }
.bar { padding: 8px 2px; }
article { border-radius: 10px; border: 1px solid var(--edge); margin-bottom: 9px; }
article:hover { border-color: #88bfb7; }
.chosen { border-color: #73bfb4; background: var(--wash); }
label { padding: 12px 12px 6px; align-items: flex-start; }
input[type=checkbox] { accent-color: var(--teal); flex: none; width: 17px; height: 17px; margin: 2px 2px 0 0; }
.line { flex-wrap: wrap; font-size: 13px; }
b { color: var(--teal); font-size: 15px; }
small, em { padding: 2px 6px; background: #e7effa; color: #365c85; border-radius: 5px; font-size: 12px; }
em { color: #9c5221; background: #fff1e0; font-style: normal; }
.preview { margin-top: 6px; display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; line-height: 1.6; white-space: pre-line; }
.info { padding: 0 12px 10px 39px; color: var(--muted); display: flex; flex-wrap: wrap; gap: 6px; justify-content: space-between; font-size: 13px; }
.shared { color: #345e99; }
details[open] { width: 100%; }
summary { color: var(--teal); }
p { white-space: pre-wrap; line-height: 1.75; font-size: 13px; margin: 8px 0; }
.review-head { flex-wrap: wrap; color: var(--teal); }
.review-head strong { font-size: 16px; color: var(--ink); }
.review > p { color: var(--muted); padding-bottom: 10px; border-bottom: 1px solid var(--edge); }
.line button { margin-left: auto; color: #ab3e39; }
.linked { padding: 7px 4px 12px; border-bottom: 1px solid var(--edge); }
.linked summary { margin-top: 4px; color: var(--muted); font-size: 13px; }
.removed { padding: 8px; border-radius: 10px; color: #944834; background: #fff4ef; }
.removed button { color: var(--teal); }
.empty { color: var(--muted); text-align: center; padding: 28px 8px; }
.switcher { display: none; }
@media (max-width: 960px) {
  .tools { grid-template-columns: minmax(0, 1fr) auto; }
  .tools input { grid-row: 1; grid-column: 1 / -1; }
}
@media (max-width: 760px) {
  .binding { grid-template-columns: minmax(0, 1fr); grid-template-rows: auto minmax(0, 1fr); padding: 8px; gap: 8px; }
  section { padding: 10px; }
  .switcher { display: flex; gap: 4px; background: #e2ecf1; padding: 3px; border-radius: 9px; }
  .switcher button { flex: 1; font-size: 13px; padding: 8px 0; color: var(--muted); }
  .switcher [aria-pressed=true] { background: white; border-radius: 7px; color: var(--teal); }
  .hidden { display: none; }
  .tools input, .tools select { font-size: 16px; }
}
</style>
