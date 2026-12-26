<script setup>
import { computed, inject, ref, watch } from 'vue'
import { num } from './workspace'
const w = inject('panorama')
const d = computed(() => w.drawer),
  e = computed(() => w.editor)
const fields = {
  cause: '归因路径',
  description: '分析描述',
  feedback: '分析反馈',
  special: '特殊问题',
  comment: '分析说明 / 核查方向 / 推广条件',
  exclude: '纳入范围',
  theme: '主题',
  value: '亮点类型',
  example: '代表案例',
  decision: '复发结论',
  evidence: '引用问题（i编号，半角逗号分隔）',
}
const editable = {
  issue: ['cause', 'description', 'feedback', 'special', 'comment', 'exclude'],
  pair: ['decision', 'comment'],
  highlight: ['value', 'theme', 'example', 'comment', 'description', 'exclude'],
  record: ['exclude'],
  summary: ['comment', 'evidence'],
}
const options = computed(() => ({
  cause: [...w.report.rules.paths, '待确认'],
  feedback: ['已整改', '站级无法整改', '未反馈'],
  special: ['选用', '不选用', '待确认'],
  decision: ['待确认', '持续未解决', '整改后再发', '不同设备同类', '排除', '依据不足'],
  value: ['具体做法', '影像留痕', '待确认'],
  exclude: [false, true],
  example: [true, false],
}))
const names = {
  id: '业务 ID',
  day: '日期',
  name: '站点',
  title: '表与版本',
  external: '外部 ID',
  dim: '业务维度',
  dept: '部门',
  status: '流程状态',
  audit_status: '审核',
  confirmation: '确认',
  sign_status: '签名',
  station_manager_signed_at: '签名时间',
  batch_id: '批次',
  batch_date: '批次日',
  inspection_id: '巡检记录',
  standard_detail_text: '登记规范',
  codes: '历史内部编码',
  internal_standard_detail_text: '内部原文',
  options: '归因候选',
  ruleCause: '规则结果',
  basis: '依据',
  created_at: '登记时间',
  rectification_note: '整改说明',
  rectification_at: '最新反馈',
  review_result: '复核结果',
  review_at: '复核时间',
  review_note: '复核说明',
  days: '间隔天数',
  sim: '文本相似度',
  aiSpecial: 'AI 推荐',
  area: '片区',
  asset_type: '资产',
  is_consolidated: '并表',
  state: '状态',
  reason: '排除原因',
  hypothesis: '可能原因',
  ...fields,
}
const field = ref(''),
  val = ref(''),
  batch = computed(() => editable[d.value?.query.kind])
const canEdit = computed(() => batch.value && w.can('edit') && w.live)
watch(field, () => (val.value = options.value[field.value]?.[0] ?? ''))
watch(d, () => (field.value = ''), { immediate: true })
function edit(keys, undo = false) {
  if (!keys.length || (!undo && !field.value)) return
  w.modify(
    { keys, undo, values: { [field.value]: val.value } },
    (undo ? '撤销全部修订' : '调整' + fields[field.value]) + ' · ' + keys.join('、'),
  )
}
function mapping(std) {
  const path = field.value === 'cause' ? val.value : null
  if (!path || path === '待确认') return
  const rules = JSON.parse(JSON.stringify(w.plan.rules))
  rules.mapping[std.id] = path
  w.modify({ rules }, '规范 ' + std.id + ' 映射到 ' + path)
}
Object.assign(names, {
  banSource: '禁止项判据',
  firstFeedback: '首次反馈时间',
  closedAt: '最后闭环事件',
  timing: '反馈耗时',
  duration: '天数',
})
const list = computed(() => d.value?.query.filters || {})
const levels = computed(() => {
  const paths = w.report.rules.paths.map((path) => path.split('/'))
  const f = list.value
  return [
    ['nature', '性质', [...new Set(paths.map((p) => p[0])), '待确认']],
    ['big', '大类', [...new Set(paths.filter((p) => !f.nature || p[0] === f.nature).map((p) => p[1]))]],
    [
      'small',
      '小类',
      [
        ...new Set(
          paths.filter((p) => (!f.nature || p[0] === f.nature) && (!f.big || p[1] === f.big)).map((p) => p[2]),
        ),
      ],
    ],
  ]
})
function narrow(key, value) {
  const q = list.value
  q[key] = value
  if (key === 'nature') delete q.big
  if (key !== 'small') delete q.small
  delete q.cause
  w.search()
}
function focus(x) {
  d.value.selected = [x.key]
  field.value = batch.value[0]
  document.querySelector('.pa-scroll')?.scrollTo(0, 0)
}
</script>
<template>
  <div class="pano pa-mask" v-if="d" @click.self="w.drawer = null" @keydown.esc="w.drawer = null">
    <section class="pa-drawer" role="dialog" aria-label="查看依据">
      <div class="pa-row">
        <div>
          <small
            >{{ w.report.id ? 'V' + w.report.id : '草稿' }} · {{ w.report.at.slice(0, 16) }} ·
            {{ d.total }} 条</small
          >
          <h2>{{ d.title }}</h2>
        </div>
        <button @click="w.drawer = null">关闭</button>
      </div>
      <form class="pa-actions" @submit.prevent="w.search()">
        <input v-model="d.query.q" placeholder="搜索编号、站点、标签或描述" />
        <template v-if="d.query.kind === 'issue' && list.mode !== 'online'">
          <select
            v-for="[k, t, items] in levels"
            :key="k"
            :value="list[k] || ''"
            @change="narrow(k, $event.target.value)"
          >
            <option value="">全部{{ t }}</option>
            <option v-for="path in items" :key="path">{{ path }}</option>
          </select>
          <button v-if="list.cause" type="button" @click="narrow('nature', '')">{{ list.cause }} ×</button>
        </template>
        <label><input type="checkbox" v-model="d.query.anomaly" />仅异常</label
        ><label><input type="checkbox" v-model="d.query.changed" />仅修订</label
        ><button class="pa-main">筛选</button>
      </form>
      <div class="pa-scroll">
        <div class="pa-score" v-if="canEdit && d.selected.length">
          <div class="pa-actions">
            <b>已选 {{ d.selected.length }} 条</b
            ><select v-model="field">
              <option value="">选择调整项</option>
              <option v-for="k in batch" :key="k" :value="k">{{ fields[k] }}</option>
            </select>
            <select v-if="options[field]" v-model="val">
              <option v-for="x in options[field]" :key="String(x)" :value="x">
                {{ typeof x === 'boolean' ? (field === 'exclude' ? (x ? '排除' : '纳入') : x ? '是' : '否') : x }}
              </option>
            </select>
            <textarea v-else-if="field" v-model="val" rows="2" :placeholder="fields[field]"></textarea>
            <button class="pa-main" :disabled="!field" @click="edit(d.selected)">预览调整</button>
            <button @click="edit(d.selected, true)">撤销修订</button>
          </div>
        </div>
        <p v-else-if="!w.live">历史版本只读，请切换最新结果后调整。</p>
        <article v-for="x in d.items" :key="x.key" class="pa-proof">
          <div class="pa-row">
            <b
              ><input v-if="canEdit" type="checkbox" v-model="d.selected" :value="x.key" /> #{{ x.key }}
              {{ x.name }} {{ x.day }} {{ x.title }}</b
            >
            <button v-if="canEdit" @click="focus(x)">调整</button>
          </div>
          <p>{{ x.description || x.content || x.comment }}</p>
          <p v-if="x.reason || x.stale || x.conflict" class="bad">
            {{ x.reason }} {{ x.stale ? '上游已变化，原修订暂停使用' : '' }} {{ x.conflict ? '证据存在冲突' : '' }}
          </p>
          <div class="pa-actions">
            <em>{{ x.manual ? '人工修订' : x.basis || '规则计算' }}</em
            >{{ x.cause || x.decision || x.value }} {{ x.reuse ? '复用 V' + x.reuse : '本版' }} {{ x.comment }}
          </div>
          <div class="pa-notes" v-if="x.proof">
            <p v-for="a in x.proof" :key="a.key">
              <b>{{ a.key }} · {{ a.day }} {{ a.name }}</b
              ><br />{{ a.description }}<br />{{ a.feedback }} {{ a.rectification_at }} {{ a.rectification_note }}
            </p>
          </div>
          <p v-if="x.kind === 'pair'">
            {{ x.days }} 天 · LCS {{ num(x.sim, 3) }} / 阈值 {{ w.report.rules.similarity }}
          </p>
          <details :open="d.total === 1">
            <summary>字段、规范与计算依据</summary>
            <dl>
              <template v-for="(label, k) in names" :key="k"
                ><template v-if="x[k] != null && x[k] !== ''"
                  ><dt>{{ label }}</dt>
                  <dd>{{ x[k] }}</dd></template
                ></template
              >
            </dl>
            <template v-for="s in [x.standard || (x.kind === 'standard' ? x : null)].filter(Boolean)" :key="s.id">
              <h3>当前快照 · 外部规范 {{ s.id }} · {{ s.group }}</h3>
              <p v-for="a in s.fields" :key="a.label">{{ a.label }}：{{ a.value }}</p>
              <div v-for="c in s.candidates" :key="c.id" class="pa-score">
                <b>{{ c.code }} · {{ c.valid ? '有效' : '停用或封存' }}</b>
                <p>{{ c.content }}</p>
                <small>{{ c.tags.map((t) => t.group_name + ' #' + t.id + ' ' + t.tag_name).join(' / ') }}</small>
              </div>
              <button @click="w.open('issue', { external: s.id }, '同规范问题')">同规范问题</button>
              <button v-if="w.can('rules') && w.live && field === 'cause' && val !== '待确认'" @click="mapping(s)">
                将所选路径设为规范级映射
              </button>
            </template>
            <pre v-if="x.facts">{{ x.facts }}</pre>
            <p v-for="ev in x.events" :key="ev.created_at + ev.action_type">
              {{ ev.created_at }} · 第 {{ ev.round_no }} 轮 · {{ ev.from_status }} → {{ ev.to_status }}
              {{ ev.result }}
            </p>
            <details v-if="x.raw">
              <summary>原始只读副本</summary>
              <pre>{{ x.raw }}</pre>
            </details>
            <details v-if="x.change">
              <summary>人工修订记录</summary>
              <pre>{{ x.change }}</pre>
            </details>
          </details>
          <details v-for="(a, k) in x.ai" :key="k">
            <summary>
              {{ w.info.scenes[k] }} · {{ a.state }} ·
              {{ a.ai_called ? '本次调用' : a.origin ? '复用 V' + a.origin : '未调用' }}
            </summary>
            <pre>{{ a }}</pre>
            <button
              v-if="w.live && w.can('force') && w.can('generate')"
              @click="w.generate(true, k + ':' + x.key)"
            >
              仅重做此项 · 可能计费
            </button>
          </details>
        </article>
        <p v-if="!d.items.length && !w.loading" class="pa-empty">没有符合条件的明细</p>
      </div>
      <div class="pa-actions">
        <button @click="w.search(d.page - 1)" :disabled="d.page === 1">上一页</button>{{ d.page }} /
        {{ Math.ceil(d.total / 15) || 1
        }}<button @click="w.search(d.page + 1)" :disabled="d.page * 15 >= d.total">下一页</button
        ><span v-if="w.loading">读取中…</span><span class="bad">{{ w.error }}</span>
      </div>
    </section>
  </div>
  <div class="pano pa-mask" v-if="e" @keydown.esc="w.editor = null">
    <section class="pa-modal">
      <div class="pa-row">
        <h2>修订草稿</h2>
        <button @click="w.editor = null">取消</button>
      </div>
      <p>{{ e.label }}</p>
      <p v-if="e.change.values && !e.change.undo">{{ Object.values(e.change.values).join('、') }}</p>
      <textarea v-model="e.reason" placeholder="请填写本次修订原因" maxlength="300"></textarea>
      <div v-if="e.result" class="pa-score">
        <b>{{ e.result.months.join('、') }} · {{ e.result.issues }} 条问题 / {{ e.result.stations }} 站</b>
        <p>
          将更新涉及的看板、评分、排行与研判。预计待 AI
          {{ e.result.progress.remaining || 0 }} 项。仅当前选期试算，单条修订在其他包含该记录的选期同样有效。
        </p>
        <p>
          现场问题 {{ e.result.before.n }} → {{ e.result.after.n }} · 归因覆盖
          {{ e.result.before.coverage == null ? '无样本' : num(e.result.before.coverage * 100) + '%' }} →
          {{ e.result.after.coverage == null ? '无样本' : num(e.result.after.coverage * 100) + '%' }}
        </p>
      </div>
      <p class="bad">{{ w.error }}</p>
      <div class="pa-actions">
        <button @click="w.submit()" :disabled="!!w.loading">预览影响 · 免费</button>
        <button class="pa-main" :disabled="!e.reason.trim() || !e.result || !!w.loading" @click="w.submit(true)">
          确认保存草稿
        </button>
      </div>
    </section>
  </div>
</template>
