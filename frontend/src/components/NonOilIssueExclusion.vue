<script setup>
import { computed, ref, watch } from 'vue'
import { previewExclusion } from '../utils/nonOilExclusion.js'

const props = defineProps({
  issues: { type: Array, required: true },
  selected: { type: Set, required: true },
  rules: { type: Object, required: true },
})
const emit = defineEmits(['cancel', 'apply', 'remember'])
const ids = ref(props.rules.ids.join('、'))
const keywords = ref(props.rules.keywords.join('、'))
const hasRules = props.rules.ids.length + props.rules.keywords.length > 0
const list = ref(null)
watch([ids, keywords], () => list.value?.scrollTo(0, 0))
const preview = computed(() => previewExclusion(props.issues, props.selected, ids.value, keywords.value))
</script>

<template>
  <section class="exclusion" aria-label="批量剔除">
    <div class="criteria">
      <p>匹配任一规范 ID 或任一描述关键词即剔除。支持粘贴 Excel 列或用逗号、顿号、分号分隔。<strong>长期条件由所有人共享，跨日期范围自动应用。</strong></p>
      <label>
        <span>规范 ID <small>{{ preview.idCount }} 个</small></span>
        <textarea v-model="ids" aria-label="规范 ID" rows="2" placeholder="外部或内部编号，精确匹配，如 5001、CS12" />
      </label>
      <label>
        <span>问题描述关键词 <small>{{ preview.keywordCount }} 个</small></span>
        <textarea v-model="keywords" aria-label="问题描述关键词" rows="2" placeholder="描述包含即可，如 价签、过期、盘亏" />
      </label>
    </div>
    <div class="summary" aria-live="polite">
      <strong>匹配 {{ preview.matches.length }} 条</strong>
      <span>手动排除 {{ preview.matches.length - preview.removeIds.length }} 条</span>
      <button v-if="ids || keywords" type="button" @click="ids = ''; keywords = ''">清空条件</button>
    </div>
    <div ref="list" class="matches">
      <p v-if="!preview.active">输入规范 ID 或关键词，在这里预览匹配的问题。</p>
      <p v-else-if="!preview.matches.length">没有匹配的问题，请检查编号或关键词。</p>
      <article v-for="{ item, codes, keyword, included } in preview.matches" :key="item.issue_id">
        <div>
          <strong>#{{ item.issue_id }} · {{ item.station_name }}</strong>
          <span>{{ item.category_display_name }} · {{ item.report_date }}</span>
          <p>{{ item.description || '暂无问题描述' }}</p>
          <b v-if="codes.length">规范 {{ codes.join('、') }}</b>
          <b v-if="keyword">描述含「{{ keyword }}」</b>
        </div>
        <span :class="{ pending: included }">{{ included ? '条件命中' : '手动排除' }}</span>
      </article>
    </div>
    <footer>
      <span>返回后点击「保存问题选择」生效。{{ hasRules ? '清空后可删除长期条件。' : '' }}</span>
      <button type="button" @click="emit('cancel')">返回选题</button>
      <button v-if="!hasRules" type="button" :disabled="!preview.removeIds.length" @click="emit('apply', preview.removeIds)">
        仅剔除 {{ preview.removeIds.length }} 条
      </button>
      <button type="button" :disabled="!preview.active && !hasRules" @click="emit('remember', preview.rules)">
        {{ !preview.active && hasRules ? '删除长期条件' : hasRules ? '更新长期条件' : '应用并记住' }}
      </button>
    </footer>
  </section>
</template>

<style scoped>
.exclusion {
  display: flex;
  flex-direction: column;
  min-height: 0;
  height: min(670px, 72dvh);
  color: #475569;
  font-size: 13px;
}
.criteria {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 20px;
  padding: 16px 24px;
  background: linear-gradient(115deg, #ecfeff, #f8fafc);
}
.criteria p { margin: 0; grid-column: 1 / -1; line-height: 1.6; }
label span, .summary, footer, article { display: flex; align-items: center; gap: 12px; }
label span, strong { font-weight: 750; color: #15465a; }
small { color: #0e7490; }
textarea {
  display: block;
  box-sizing: border-box;
  width: 100%;
  margin-top: 6px;
  padding: 8px 12px;
  font: inherit;
  line-height: 1.55;
  border: 1px solid #b9d5e0;
  border-radius: 10px;
  resize: none;
  color: #0f172a;
  background: white;
}
textarea:focus { outline: 2px solid #0891b2; }
.summary, footer { padding: 10px 24px; background: white; border-block: 1px solid #dbeafe; }
.summary button { margin-left: auto; color: #0e7490; border: none; padding: 0; min-height: auto; }
.matches { flex: 1; min-height: 0; overflow: auto; padding: 0 24px; }
.matches > p { text-align: center; color: #64748b; margin: 24px 0; }
article { justify-content: space-between; padding: 14px 0; border-bottom: 1px solid #dbeafe; }
article div { min-width: 0; overflow-wrap: anywhere; }
article strong { margin-right: 12px; }
article span { color: #64748b; font-size: 12px; }
article > span { white-space: nowrap; }
article p { color: #1e293b; line-height: 1.6; margin: 5px 0; }
article b { display: inline-block; max-width: 100%; margin: 2px 8px 0 0; padding: 3px 7px; border-radius: 6px; background: #dcf6f6; color: #12636a; font-size: 12px; }
.pending { color: #a3430a; font-weight: 700; }
footer span { margin-right: auto; }
button { cursor: pointer; border: 1px solid #cbd5e1; padding: 0 16px; min-height: 40px; font: inherit; font-weight: 700; color: #334155; border-radius: 10px; background: white; }
footer button:last-child { color: white; border-color: transparent; background: #b54708; }
button:disabled { opacity: .5; cursor: not-allowed; }
button:enabled:hover { filter: brightness(.94); }
@media (max-width: 820px) {
  .exclusion { height: 100dvh; }
  .criteria { grid-template-columns: 1fr; gap: 8px; font-size: 12px; }
  .criteria, .summary, footer { padding: 9px 12px; }
  .matches { padding: 0 12px; }
  textarea { font-size: 16px; line-height: 1.25; padding: 5px 8px; }
  textarea::placeholder { font-size: 13px; }
  footer { flex-wrap: wrap; gap: 7px; }
  footer span { width: 100%; font-size: 12px; }
  footer button { flex: 1; padding: 0 5px; }
}
@media (max-height: 600px) {
  .exclusion { overflow: auto; }
  .criteria, .summary, footer { flex-shrink: 0; }
  .matches { flex: none; min-height: 90px; overflow: visible; }
}
</style>
