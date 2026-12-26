<script setup>
import { ref, computed, inject, watch } from 'vue'
import { states, kinds, pct } from './workspace'
const w = inject('panorama')
const r = computed(() => w.report)
const cfg = ref(null),
  page = ref(1),
  json = ref({}),
  failure = ref('')
const names = {
  paths: '分类字典（性质/大类/小类）',
  tags: '标签 ID → 分类名称',
  mapping: '外部 ID → 完整归因路径',
  routes: '检查表 ID:版本 ID → [维度,部门]',
  risk: '高危并集',
  ban: '禁止项字段词',
}
const fields = {
  threshold: '入榜条数',
  green: '绿色前列',
  red: '红色末位',
  similarity: '相似度',
  days: '复发天数',
  tail: '尾段倍数',
}
const metrics = {
  n: '现场问题',
  video: '视频问题',
  covered: '覆盖站数',
  fixed: '已整改',
  high: '高危',
  visits: '现场检查量',
  highlights: '亮点',
}
const config = () => {
  if (!w.plan?.rules) return
  cfg.value = structuredClone(JSON.parse(JSON.stringify(w.plan.rules)))
  for (const k of Object.keys(names)) json.value[k] = JSON.stringify(cfg.value[k], null, 2)
}
watch(() => w.plan, config, { immediate: true })
function save() {
  try {
    for (const k of Object.keys(names)) cfg.value[k] = JSON.parse(json.value[k])
    failure.value = ''
    w.modify({ rules: cfg.value }, '当前授权范围 · 覆盖全部月份的规则草稿')
  } catch {
    failure.value = '字典或映射格式有误，请检查括号、逗号和双引号。'
  }
}
function source(k, x) {
  const [kind, mode] = k.split(':')
  w.open(
    kind,
    { mode, ...(x === 'read' ? {} : ['included', 'exceptions'].includes(x) ? { [x]: true } : { reason: x }) },
    kinds[kind] + ' · ' + (mode === 'offline' ? '现场' : '视频'),
    true,
  )
}
function browse(k) {
  const [kind, mode] = k.split(':')
  w.open(kind, mode ? { mode } : {}, kinds[kind], true)
}
function paging(n) {
  page.value = n
  w.historyPage(n)
}
const labels = {
  read: '读取',
  included: '纳入',
  exceptions: '异常提示（可重复）',
  active: '现行',
  archived: '仅封存',
  complete: '完整',
  linked: '有挂载',
  conflict: '冲突',
  total: '外部规范',
}
const steps = [
  ['issue:offline', '01 · 问题归因', '按问题编码或外部 ID、表版本补配 → 检查标签 → 每题最多一个主因。'],
  ['pair', '02 · 跨期复发', '同站同表版本同外部规范 → 相隔天数 → 文本初筛与复判；仅选中月份。'],
  ['issue:offline', '03 · 特殊问题', '标星与规则独立 → AI 建议 → 人工选用、说明影响和核查方向。'],
  ['highlight', '04 · 亮点评价', '审核通过 → 具体做法、影像或待确认 → 主题、案例和推广条件。'],
  ['summary', '05 · 管理研判', '统计事实 → 可能原因与建议 → 确认文字及引用。'],
]
const pipeline = computed(() => {
  const b = r.value.board
  return [
    [r.value.coverage.total, r.value.coverage.total - r.value.coverage.pending, '已归因', 'cause'],
    [r.value.sources['pair:offline']?.read || 0, r.value.sources['pair:offline']?.included || 0, '入选对', 'pair'],
    [b.metrics.n, b.selected, '选用', 'special'],
    [b.metrics.highlights, b.examples, '代表案例', 'highlight'],
    [1, b.comment ? 1 : 0, '已研判', 'summary'],
  ]
})
</script>
<template>
  <template v-if="w.tab === 1 && r">
    <section class="pa-card">
      <h2>来源对账</h2>
      <p>读取按业务主键去重；同一问题只计一次。纳入与各排除原因互斥；异常提示可重叠。</p>
      <div class="pa-actions">
        <button
          v-for="k in [
            'record:offline',
            'record:online',
            'issue:offline',
            'issue:online',
            'highlight',
            'station',
            'standard',
          ]"
          :key="k"
          @click="browse(k)"
        >
          {{ k.endsWith('offline') ? '现场' : k.endsWith('online') ? '视频' : '' }}{{ kinds[k.split(':')[0]] }}
        </button>
      </div>
      <article class="pa-line" v-for="(x, k) in r.sources" :key="k">
        <h3>{{ kinds[k.split(':')[0]] }} / {{ k.endsWith('offline') ? '现场' : '视频' }}</h3>
        <div class="pa-actions">
          <button v-for="(n, t) in x" :key="t" @click="source(k, t)">{{ labels[t] || t }} {{ n }}</button>
        </div>
      </article>
    </section>
  </template>
  <template v-if="w.tab === 2 && r">
    <section class="pa-card">
      <div class="pa-row">
        <h2>归因台账 · 现场 {{ r.coverage.total }} 题</h2>
        <button class="pa-main" @click="browse('issue:offline')">查看与批量确认</button>
      </div>
      <div class="pa-actions">
        <button
          v-for="[label, n, key] in [
            ['完整引用', r.coverage.cited, 'validCodes'],
            ['历史失配', r.coverage.mismatch, 'mismatch'],
            ['规则唯一归因', r.coverage.unique, 'unique'],
            ['待确认', r.coverage.pending, 'cause'],
          ]"
          :key="key"
          @click="
            w.open(
              'issue',
              { mode: 'offline', included: true, [key]: key === 'cause' ? '待确认' : true },
              label,
              true,
            )
          "
        >
          {{ label }} {{ n }} · {{ pct(r.coverage.total ? n / r.coverage.total : null) }}
        </button>
      </div>
      <div v-if="r.coverage.pending && r.coverage.reasons" class="pa-line">
        <b>待确认原因</b>
        <div class="pa-actions">
          <button
            v-for="(n, reason) in r.coverage.reasons"
            :key="reason"
            @click="w.open('issue', { mode: 'offline', included: true, cause: '待确认', pendingReason: reason }, reason, true)"
          >
            {{ reason }} · {{ n }}
          </button>
        </div>
      </div>
    </section>
    <section class="pa-card">
      <div class="pa-row">
        <h2>规范覆盖检查</h2>
        <button @click="w.load(null)">重新检查现状</button>
      </div>
      <p v-if="!w.info.library">未获巡检规范库查看权限，不读取候选正文和标签。</p>
      <p v-else>有效候选只统计启用的关联。历史问题可参考同版本的封存关系；原文补充判断不会改写规范绑定。</p>
      <article class="pa-line" v-for="(x, k) in r.coverage.groups" :key="k">
        <b
          >{{ r.tables[k]?.name }} · v{{ r.tables[k]?.version_number || '?' }} ·
          {{ r.tables[k]?.mode === 'online' ? '视频' : '现场' }} · {{ k }}</b
        >
        <div class="pa-actions">
          <button
            v-for="t in [
              'total',
              'active',
              'linked',
              '零候选',
              '唯一候选',
              '多候选',
              'archived',
              'complete',
              'conflict',
            ]"
            :key="t"
            @click="
              w.open(
                'standard',
                { table: k, ...(t === 'total' ? {} : t.includes('候选') ? { group: t } : { [t]: true }) },
                labels[t] || t,
                true,
              )
            "
          >
            {{ labels[t] || t }} {{ x[t] || 0 }}
          </button>
        </div>
      </article>
    </section>
  </template>
  <section v-if="w.tab === 3 && r" class="pa-card">
    <h2>分析链路 · {{ r.algorithm }}</h2>
    <article class="pa-line" v-for="([k, t, s], i) in steps" :key="t">
      <div class="pa-row">
        <strong>{{ t }}</strong
        ><button @click="browse(k)">输入 / 输出 / 调整记录</button>
      </div>
      <p>{{ s }}</p>
      <div class="pa-row">
        <span>输入 {{ pipeline[i][0] }}</span>
        <progress
          style="flex: 1; accent-color: var(--teal)"
          :max="pipeline[i][0] || 1"
          :value="pipeline[i][1]"
        ></progress>
        <b>{{ pipeline[i][2] }} {{ pipeline[i][1] }}</b>
        <span>{{ r.rules.ai.includes(pipeline[i][3]) ? 'AI 已启用' : '规则 / 人工' }}</span>
      </div>
    </article>
    <p>
      AI 场景：{{
        r.rules.ai.map((x) => w.info.scenes[x] + ' · ' + (r.models[x] || '无模型')).join(' / ') ||
        '未开启，仅规则计算'
      }}
    </p>
  </section>
  <section v-if="w.tab === 4 && r" class="pa-card">
    <h2>本版统计口径 · {{ r.rules.unit }}</h2>
    <div class="pa-notes">
      <p>
        <b>范围与检查量</b>
        审核通过、未销毁，含未闭环及申诉。视频另需确认。按检查日归月，缺记录退到登记日。亮点独立按登记月。站月按站＋月去重；批次按站＋批次，缺失按站日。含零问题检查。
      </p>
      <p>
        <b>密度与反馈</b> 现场条数 ÷ 检查量；站均密度另取各有分母站算术均值。点亮＝已整改
        ÷（已整改＋站级无法整改），反馈率＝两类反馈 ÷ 问题，闭环率仅按当前已闭环。无反馈不代表未查看。
      </p>
      <p>
        <b>评分</b> 密度、严重度、整改权重 {{ r.rules.weights.join(' / ') }}%。密度按 0、P25、P50、P75、{{
          r.rules.tail
        }}
        倍 P75 在 100、90、75、60、30
        之间线性插值，尾段为推定，重合取首个端点。严重度＝max(20,100−150×高危占比)，高危按
        {{ r.rules.risk.join('、') }} 去重。整改按点亮百分制，无反馈记零。
      </p>
      <p>
        <b>分级</b> 所有已检站为密度基准。无问题或无检查量不评分；至少
        {{ r.rules.threshold }} 条入榜。同分同名次，跨界暂停授色，样本不足暂停前 {{ r.rules.green }} 绿、后
        {{ r.rules.red }} 红。其余中位数以上蓝、以下橙。片区各项只平均有分母站。
      </p>
      <p>
        <b>复发与扩散</b> 两两配对，相隔 ≥ {{ r.rules.days }} 天，去标点空格、转小写，2×最长公共子序列长度 ÷ 总长度
        ≥ {{ r.rules.similarity }}；非认定依据。扩散率为小类涉及已检站数 ÷ 同范围现场已检站。
      </p>
      <p>
        <b>反馈时长</b>
        登记至最后一次反馈，按连续天数上界分桶，重提取最新。缺失或负值单列；闭环以流转记录为准。归因覆盖不代表准确率。无数据不推断环比变化。
      </p>
    </div>
    <template v-if="cfg && w.can('rules') && w.can('detail')">
      <h2>规则草稿 · 当前授权范围</h2>
      <div class="pa-fields">
        <label
          >检查量<select v-model="cfg.unit">
            <option>站月</option>
            <option>批次</option>
          </select></label
        >
        <label v-for="(x, i) in ['密度 %', '严重度 %', '整改 %']" :key="x"
          >{{ x }}<input type="number" v-model.number="cfg.weights[i]"
        /></label>
        <label v-for="(x, k) in fields" :key="k">{{ x }}<input type="number" v-model.number="cfg[k]" /></label>
      </div>
      <h3>可选 AI 场景 · 模型在大模型管理配置</h3>
      <div class="pa-actions">
        <label v-for="(x, k) in w.info.scenes" :key="k"
          ><input type="checkbox" :value="k" v-model="cfg.ai" />{{ x }}</label
        >
      </div>
      <details v-for="(v, k) in names" :key="k">
        <summary>{{ v }} · JSON</summary>
        <textarea rows="7" v-model="json[k]"></textarea>
      </details>
      <p class="bad">{{ failure }}</p>
      <button class="pa-main" @click="save">校验并预览影响</button>
    </template>
  </section>
  <template v-if="w.tab === 5">
    <section v-if="r" class="pa-card">
      <h3>
        {{ r.id ? 'V' + r.id : '预览' }} · {{ states[r.state] }} · 实际请求 {{ r.progress.calls || 0 }} 次 /
        {{ r.progress.tokens || 0 }} Tokens / ¥{{ r.progress.cost || 0 }} · 费用待核
        {{ r.progress.unpriced || 0 }} 次 · AI 复用 {{ r.progress.aiReuse || 0 }}
      </h3>
      <p v-for="(c, k) in r.progress.stages" :key="k">
        {{ w.info.scenes[k] }}：{{
          Object.entries(c)
            .map(([t, n]) => (({ new: '新算', reuse: '复用' })[t] || t) + ' ' + n)
            .join(' / ')
        }}
      </p>
      <details v-if="r.tasks?.length">
        <summary>待生成或失败项 · 前 50 条，补齐时跳过已成功项</summary>
        <button
          v-for="x in r.tasks"
          :key="x.key"
          class="pa-entry"
          @click="
            w.open(
              x.key.startsWith('pair')
                ? 'pair'
                : x.key.startsWith('summary')
                  ? 'summary'
                  : x.key.startsWith('highlight')
                    ? 'highlight'
                    : 'issue',
              { key: x.key.slice(x.key.indexOf(':') + 1) },
              x.key,
              true,
            )
          "
        >
          {{ x.key }} · {{ x.state }}
        </button>
      </details>
    </section>
    <section class="pa-card">
      <h2>所选月份 · 生成历史</h2>
      <p v-if="!w.history.length">暂无保存的画像版本。</p>
      <div class="pa-line pa-row" v-for="x in w.history" :key="x.id">
        <b>V{{ x.id }} · {{ states[x.state] }} · {{ x.created_at.slice(0, 19) }}</b>
        <div class="pa-actions" v-if="['partial', 'ready'].includes(x.state)">
          <button @click="w.load(x.id)">打开版本</button
          ><button v-if="r?.id && w.can('detail')" @click="w.compare(x.id)">对比当前</button>
          <button
            v-if="w.can('edit') && w.can('rules') && w.can('detail')"
            @click="w.modify({ restore: x.id }, '恢复所选月份的修订及范围规则，不改原始数据')"
          >
            恢复到草稿
          </button>
        </div>
      </div>
      <div v-if="w.changes" class="pa-score">
        新增 {{ w.changes.added }} / 移除 {{ w.changes.removed }} / 变化 {{ w.changes.modified }} · 规则
        {{ w.changes.rules.join('、') || '未变' }}
        <p v-for="(t, k) in metrics" :key="k">{{ t }} {{ w.changes.before[k] }} → {{ w.changes.after[k] }}</p>
      </div>
      <h3 v-if="w.can('detail')">范围内修订记录</h3>
      <details v-for="x in w.audit" :key="x.id">
        <summary>{{ x.created_at.slice(0, 19) }} · 操作者 #{{ x.actor }} · {{ x.reason }}</summary>
        <pre>{{ x.before_data }}</pre>
        调整后
        <pre>{{ x.after_data }}</pre>
      </details>
      <div class="pa-actions">
        <button :disabled="page === 1" @click="paging(page - 1)">上一页</button>{{ page
        }}<button :disabled="Math.max(w.audit.length, w.history.length) < 20" @click="paging(page + 1)">
          下一页
        </button>
      </div>
    </section>
  </template>
</template>
