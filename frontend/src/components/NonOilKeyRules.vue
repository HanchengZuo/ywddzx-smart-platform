<template>
  <button class="configure" type="button" :disabled="busy" @click="open">
    <svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true">
      <path d="M3 7h5m6 0h7M3 17h9m6 0h3"/><circle cx="11" cy="7" r="3"/><circle cx="15" cy="17" r="3"/>
    </svg>
    配置分类规则
  </button>
  <Teleport to="body">
    <dialog ref="dialog" class="key-rules" aria-labelledby="key-rules-title" @cancel="saving && $event.preventDefault()">
      <header>
        <div><small>非油检查报告 · 全局共享</small><h3 id="key-rules-title">重点问题分类规则</h3></div>
        <button type="button" :disabled="saving" aria-label="关闭" @click="dialog.close()">×</button>
      </header>
      <div class="body">
        <p v-if="loading" role="status">正在读取分类规则…</p>
        <template v-else-if="previous">
          <section>
            <label for="key-products">重点商品 <span>AI 识别 · {{ products.length }} 个名称</span></label>
            <p>每行一个名称，或用逗号、顿号分隔。请一并填写常用简称。</p>
            <textarea id="key-products" v-model="names" rows="3" placeholder="输入商品名或简称"></textarea>
          </section>
          <section>
            <h4>按外部规范 ID 归类</h4>
            <p>可粘贴 Excel 一列 ID。未命中或留空时由 AI 判断，已人工调整的问题保持不变。</p>
            <div v-for="category in categories" :key="category" class="rule">
              <label :for="'rule-' + category">{{ category }}
                <span>{{ codes[category].length ? '命中 ' + hits(category) + ' 条' : 'AI 识别' }}</span>
              </label>
              <textarea :id="'rule-' + category" v-model="inputs[category]" rows="2"
                placeholder="输入外部规范 ID，多个用逗号或换行分隔"></textarea>
            </div>
          </section>
          <aside>保存后对所有月份生效。修改商品名单后，未命中 ID 的自动分类需重新生成报告后更新。保存规则不调用 AI。</aside>
          <small>{{ savedLabel }}</small>
        </template>
      </div>
      <div v-if="error || validation" class="warning" role="alert">{{ error || validation }}</div>
      <footer>
        <button type="button" :disabled="!previous || saving" @click="fill(defaults)">恢复默认</button>
        <button type="button" :disabled="saving" @click="dialog.close()">取消</button>
        <button type="button" class="save" :disabled="!!validation || !previous || saving || !changed" @click="save">
          {{ saving ? '保存中…' : '保存规则' }}
        </button>
      </footer>
    </dialog>
  </Teleport>
</template>

<script setup>
import { computed, ref, watch } from 'vue'
import axios from 'axios'
import { splitStandardIds } from '@/utils/standardIdFilters.js'
import { standardNumber } from '@/utils/standardNumber.js'

const props = defineProps({ issues: Array, busy: Boolean, savedLabel: String })
const emit = defineEmits(['saved'])
const endpoint = '/api/inspection-reports/non-oil-key-rules'
const categories = ['月度盘点', '商品过期', '团购问题']
const dialog = ref(null)
const loading = ref(false)
const saving = ref(false)
const error = ref('')
const previous = ref(null)
const defaults = ref(null)
const names = ref('')
const inputs = ref({})
const products = computed(() => [...new Set(names.value.split(/[\n\r\t,，、;；]+/).map(s => s.trim()).filter(Boolean))])
const codes = computed(() => Object.fromEntries(categories.map(cat => [cat, splitStandardIds(inputs.value[cat])])))
const changed = computed(() => previous.value && (
  JSON.stringify(previous.value.products) !== JSON.stringify(products.value) ||
  categories.some(cat => JSON.stringify(codes.value[cat]) !== JSON.stringify(previous.value.standards[cat]))
))
const validation = computed(() => {
  if (!previous.value) return ''
  if (!products.value.length || products.value.length > 60) return '请配置 1 至 60 个商品名称。'
  const used = new Map()
  for (const cat of categories) {
    for (const id of codes.value[cat]) {
      if (used.has(id)) return '外部规范 ID ' + id + ' 同时出现在' + used.get(id) + '和' + cat + '，请只保留一处。'
      used.set(id, cat)
    }
  }
  return ''
})
const hits = cat => props.issues.filter(item => item.classification_source !== 'manual' &&
  codes.value[cat].includes(standardNumber(item.external_standard_id))).length

watch([names, codes], () => { error.value = '' })
function fill(rules) {
  names.value = rules.products.join('、')
  inputs.value = Object.fromEntries(categories.map(cat => [cat, rules.standards[cat].join(', ')]))
}
async function open() {
  if (loading.value) return
  previous.value = null
  loading.value = true
  error.value = ''
  dialog.value.showModal()
  try {
    const { data } = await axios.get(endpoint)
    defaults.value = data.defaults
    fill(data.rules)
    previous.value = data.rules
  } catch (e) {
    error.value = e.response?.data?.error || '读取规则失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}
async function save() {
  saving.value = true
  try {
    await axios.put(endpoint, { rules: { products: products.value, standards: codes.value }, previous: previous.value })
    dialog.value.close()
    emit('saved')
  } catch (e) {
    error.value = e.response?.data?.error || '保存规则失败，请稍后重试。'
  } finally {
    saving.value = false
  }
}
</script>

<style scoped>
.configure, .key-rules button {
  font: inherit; font-size: 14px; font-weight: 650; min-height: 40px; padding: 0 16px;
  background: white; color: #324c60; border: 1px solid #c8d7e1; border-radius: 8px; cursor: pointer;
}
.configure { display: flex; gap: 7px; align-items: center; min-height: 42px; border-color: #75aca3; color: #07685c; background: #edf9f6; }
.configure:enabled:hover, .key-rules button:enabled:hover { filter: brightness(.95); }
.configure:disabled, .key-rules button:disabled { opacity: .55; cursor: not-allowed; }
.key-rules {
  width: min(660px, 94vw); max-height: 90dvh; border: 0; padding: 0; margin: auto;
  color: #17374b; border-radius: 18px; box-shadow: 0 24px 70px #081c3633;
}
.key-rules[open] { display: flex; flex-direction: column; }
.key-rules::backdrop { background: #0e213b75; backdrop-filter: blur(3px); }
header, footer { display: flex; align-items: center; gap: 10px; padding: 16px 22px; }
header { justify-content: space-between; background: linear-gradient(115deg,#e8f7f3,#f4f9ff); }
header button { padding: 0 12px !important; font-size: 20px !important; }
h3 { margin: 5px 0 0; font-size: 20px; }
small { color: #547269; font-size: 12px; }
.body { padding: 20px 22px; overflow-y: auto; }
section + section { margin: 20px 0 14px; padding-top: 18px; border-top: 1px solid #dfebf0; }
h4, label { display: flex; align-items: center; gap: 10px; margin: 0; font-size: 15px; font-weight: 700; }
label span { background: #e7f6f3; padding: 4px 8px; border-radius: 6px; color: #107264; font-size: 12px; }
p, aside, .warning { font-size: 13px; line-height: 1.65; margin: 7px 0 12px; color: #536e80; }
textarea { box-sizing: border-box; display: block; width: 100%; border: 1px solid #c9d9e3; border-radius: 9px; padding: 9px 12px; font: inherit; font-size: 14px; line-height: 1.5; resize: vertical; }
textarea:focus { outline: 2px solid #178576; }
.rule { display: grid; grid-template-columns: 105px 1fr; gap: 8px; margin-top: 10px; }
.rule label { flex-direction: column; align-items: flex-start; justify-content: center; font-size: 14px; gap: 5px; }
aside { padding: 10px 12px; border-radius: 8px; background: #f2f7fa; }
.warning { color: #aa3d17; padding: 8px 20px; margin: 0; background: #fff4e9; }
footer { border-top: 1px solid #e0e9ef; }
footer button:first-child { margin-right: auto; }
.key-rules .save { color: white; background: #087363; border-color: #087363; }
@media(max-width: 540px) {
  header, footer, .body { padding: 14px; }
  .rule { grid-template-columns: 1fr; }
  .rule label { flex-direction: row; align-items: center; justify-content: flex-start; }
  .key-rules button { padding: 0 10px; }
}
</style>
