<script setup>
import DataTable from '@/components/DataTable.vue'
import { computed, inject, ref, watch } from 'vue'
import { topics, num, pct, period } from './workspace'
import Chart from './ProfileChart.vue'
const w = inject('panorama')
const v = computed(() => w.view),
  m = computed(() => v.value.metrics),
  r = computed(() => w.report.rules)
const f = computed(() => w.filters),
  topic = computed(() => w.topic),
  video = computed(() => topic.value === 5)
const lamps = ref(false),
  sort = ref('rank'),
  page = ref(1),
  selected = ref(''),
  ascending = ref(true)
const menus = { dept: '归口部门', area: '片区', station: '站点', dim: '业务维度', table: '检查表版本' }
const lists = computed(() => {
  const all = Object.values(w.report.tables || {})
  const s = w.report.board.stations
  const list = (values) => [...new Set(values)].filter(Boolean).map((x) => [x, x])
  const names = ['质量健康安全环保部', '发展计划部', '非油事业部', '油气事业部', '财务部', '未匹配']
  const routes = Object.values(r.value.routes || {})
  return {
    dept: list([...names, ...routes.map((x) => x[1])]),
    area: list(s.map((x) => x.area)),
    station: s.filter((x) => !f.value.area || x.area === f.value.area).map((x) => [x.id, x.name]),
    table: all.filter((x) => x.version).map((x) => [x.id + ':' + x.version, x.name + ' v' + x.version_number]),
    dim: list([
      '安全环保',
      '设备设施',
      '计量质量',
      '非油业务',
      '现场运营与服务',
      '财务合规',
      '环境无异味',
      '未匹配',
      ...routes.map((x) => x[0]),
    ]),
  }
})
function select(k, x) {
  const next = { ...f.value, [k]: x }
  if (k === 'area') delete next.station
  if (!x) delete next[k]
  w.apply(next)
}
function inspect(key = '', val = '', kind = 'issue', opt = {}) {
  w.open(
    kind,
    { mode: video.value ? 'online' : 'offline', ...(key ? { [key]: val } : {}), ...opt },
    String(val || '统计依据'),
  )
}
const kpis = computed(() => {
  const t = m.value
  if (video.value)
    return [
      ['有效视频问题', t.video],
      ['已检站点', t.videoCovered, 'record'],
      ['检查量', t.videoVisits, 'record'],
      ['禁止项', v.value.ban, 'issue', { ban: true }],
      ['重复组合', v.value.repeated.length, 'repeat'],
      ['可比站点', v.value.paired, 'paired'],
    ]
  if (topic.value === 7)
    return [
      ['已审核亮点', t.highlights, 'highlight'],
      ['代表案例', v.value.examples, 'highlight', { example: true }],
      ...Object.entries(v.value.hlValue).map(([key, n]) => [key, n, 'highlight', { value: key }]),
    ]
  if (topic.value === 6)
    return [
      ['原始标星', v.value.marked, 'issue', { is_excellent: true }],
      ['规则推荐', v.value.recommended, 'issue', { recommend: true }],
      ['AI 推荐', v.value.aiSpecial, 'issue', { aiSpecial: '推荐' }],
      ['人工选用', v.value.selected, 'issue', { special: '选用' }],
    ]
  return [
    ['现场问题', t.n],
    ['已检站点', t.covered, 'record'],
    ['检查量 · ' + r.value.unit, t.visits, 'record'],
    ['条 / ' + r.value.unit, num(t.density)],
    ['归因覆盖', pct(t.coverage)],
    ['整改点亮', pct(t.rect), 'issue', { feedback: ['已整改', '站级无法整改'] }],
  ]
})
function drill([label, , kind = 'issue', opt]) {
  if (kind === 'repeat') {
    document.querySelector('.pa-combos')?.scrollIntoView()
    return
  }
  if (kind === 'paired') {
    w.open(
      'station',
      { station: v.value.stations.filter((x) => x.visits && x.videoVisits).map((x) => x.id) },
      label,
      true,
    )
    return
  }
  w.open(kind, { ...(kind === 'highlight' ? {} : { mode: video.value ? 'online' : 'offline' }), ...opt }, label)
}
const charts = computed(() => {
  const x = v.value
  const trend = Object.fromEntries(
    period(w.months[0], w.months.at(-1)).map((m) => [
      m,
      x.trend.find((y) => y.month === m)?.[video.value ? 'video' : topic.value === 7 ? 'highlights' : 'n'] ?? null,
    ]),
  )
  const monthly = ['月度趋势 · 缺月不连线', trend, 'month', 'line']
  const radar = Object.fromEntries(
    [...new Set(r.value.paths.map((x) => x.split('/')[1]))].map((k) => [k, x.big[k] || 0]),
  )
  return (
    {
      1: [
        monthly,
        ['问题性质', x.nature, 'nature', 'pie'],
        ['原因大类', x.big, 'big'],
        ['流程状态', x.status, 'status'],
        ['反馈结果', x.feedback, 'feedback'],
        ['最终反馈时长', x.timing, 'timing'],
      ],
      2: [
        ['原因雷达', radar, 'big', 'radar'],
        ['业务维度', x.dim, 'dim'],
        monthly,
        ['原因小类', x.small, 'small'],
      ],
      4: [
        ['最终反馈时长', x.timing, 'timing'],
        ['复发候选与结论', x.pair, 'decision'],
      ],
      5: [
        monthly,
        ['视频检查表', x.videoTable, 'title'],
        ['高频内容 · TOP 12', x.hot, 'content'],
        ['片区对比', Object.fromEntries(x.areas.map((a) => [a.area, a.video])), 'area'],
      ],
      7: [
        ['亮点主题', x.theme, 'theme'],
        ['部门分布', x.hlDept, 'dept'],
        monthly,
        [
          '站点分布',
          Object.fromEntries(x.stations.filter((s) => s.highlights).map((s) => [s.name, s.highlights])),
          'name',
        ],
      ],
    }[topic.value] || []
  )
})
function chartHit(key, value) {
  if (key === 'decision') return w.open('pair', { decision: value }, value)
  if (key === 'big' && value && value !== '待确认') {
    selected.value = value
    return
  }
  if (topic.value === 7)
    return w.open(
      'highlight',
      key === 'name' ? { station: v.value.stations.find((s) => s.name === value)?.id } : { [key]: value },
      value,
    )
  inspect(value ? key : '', value)
}
const ranking = computed(() => {
  const rows = v.value.stations.filter((s) =>
    video.value ? s.videoVisits || s.video : topic.value === 7 ? s.highlights : true,
  )
  // Column ordering may rearrange the video Top 15, not change membership.
  if (video.value) return rows.sort((a, b) => b.video - a.video).slice(0, 15)
  return topic.value === 7 ? rows.sort((a, b) => b.highlights - a.highlights) : rows
})
const profileOrder = computed(() => ({ sort_by: sort.value, sort_dir: ascending.value ? 'asc' : 'desc' }))
function setProfileOrder({ sort_by, sort_dir }) {
  sort.value = sort_by || (video.value ? 'video' : topic.value === 7 ? 'highlights' : 'rank')
  ascending.value = sort_by ? sort_dir === 'asc' : sort.value === 'rank'
  page.value = 1
}
function order(k) {
  ascending.value = sort.value === k ? !ascending.value : k === 'rank'
  sort.value = k
  page.value = 1
}
watch([topic, v], () => {
  selected.value = ''
  setProfileOrder({})
})
const station = computed(() => f.value.station && v.value.stations[0])
const intro = computed(
  () =>
    Object.entries(v.value.small)
      .filter(([k]) => k !== '待确认')
      .sort((a, b) => b[1] - a[1])[0],
)
const colors = { 绿: '#4de2ae', 红: '#ff6571', 蓝: '#66acff', 橙: '#ffba57' }
function stationClick(id) {
  select('station', id)
  w.topic = 2
}
</script>
<template>
  <div class="pa-filters">
    <label v-for="(label, k) in menus" :key="k" v-show="lists[k].length"
      >{{ label }}
      <select :value="f[k] || ''" @change="select(k, $event.target.value)">
        <option value="">全部</option>
        <option v-for="[id, name] in lists[k]" :key="id" :value="id">{{ name }}</option>
      </select> </label
    ><button @click="w.apply({})">清空筛选</button>
  </div>
  <nav class="pa-topics">
    <button v-for="(t, i) in topics" :key="i" :class="{ active: topic === i }" @click="w.topic = i">
      {{ t }}
    </button>
  </nav>
  <div class="pa-kpis">
    <button v-for="a in kpis" :key="a[0]" @click="drill(a)">
      {{ a[0] }}<strong>{{ a[1] }}</strong>
    </button>
  </div>
  <section v-if="topic === 0" class="pa-night">
    <div class="pa-row">
      <div>
        <small>SHANGHAI / {{ w.months.length }} 个月</small>
        <h2>点亮上海</h2>
      </div>
      <button @click="lamps = !lamps">{{ lamps ? '返回点位' : '灯光墙' }} · {{ v.stations.length }} 站</button>
    </div>
    <div class="pa-map">
      <div>
        <div class="pa-row">
          <span v-for="(color, g) in colors" :key="g" :style="{ color }">● {{ g }} {{ v.grades[g] || 0 }}</span
          ><span>未评级 {{ v.grades['未评级'] || 0 }}</span>
        </div>
        <Chart type="map" v-if="!lamps && v.stations.length > v.missing" :items="v.stations" @hit="stationClick" />
        <div class="pa-lamps" v-else>
          <button v-for="s in v.stations" :key="s.id" @click="stationClick(s.id)">
            <b :style="{ color: colors[s.grade] || '#abc' }"
              >{{ s.is_consolidated === '是' ? '◆' : '●' }} {{ s.name }}</b
            >
            <meter :value="s.rect || 0"></meter>{{ pct(s.rect) }}
          </button>
        </div>
        <small
          >颜色按授权基准分级，亮度按有效反馈中已整改占比；菱形表示台账并表。点位按系统经纬度绘制，未叠加未经核验的边界。</small
        >
      </div>
      <aside>
        <h3>片区点亮进度</h3>
        <button v-for="a in v.areas" :key="a.area" @click="select('area', a.area)">
          {{ a.area }} · {{ a.count }} 站 <b>{{ pct(a.rect) }}</b
          ><meter :value="a.rect || 0"></meter>
        </button>
        <button v-for="(n, k) in v.states" :key="k" @click="w.open('station', { ...f, state: k }, k, true)">
          {{ k }} <b>{{ n }}</b>
        </button>
        <button @click="w.open('station', { ...f, missing: true }, '坐标不可用', true)">
          缺坐标 / 未授权 <b>{{ v.missing }}</b>
        </button>
      </aside>
    </div>
  </section>
  <section v-if="[1, 2, 3].includes(topic)" class="pa-card">
    <div class="pa-row">
      <h2>{{ station?.name || '当前范围' }} · {{ station ? '站点画像' : '现场分析' }}</h2>
      <button v-if="!Object.keys(f).length" @click="w.open('summary', {}, '管理研判', true)">
        管理研判与引用
      </button>
      <button v-if="station" @click="select('station', '')">返回站点列表</button>
    </div>
    <div class="pa-actions">
      <button @click="inspect()">全站均密度 {{ num(v.meanDensity) }}</button>
      <button @click="inspect('nature', '人因')">已归因中人因 {{ pct(v.human) }}</button>
      <button @click="inspect('feedback', ['已整改', '站级无法整改'])">反馈率 {{ pct(m.feedbackRate) }}</button>
      <button @click="inspect('status', '已闭环')">闭环率 {{ pct(m.closed) }}</button>
      <button @click="inspect('status', '待整改')">待整改 {{ m.pending }}</button>
      <button v-if="intro" @click="inspect('small', intro[0])">主要短板 · {{ intro[0] }} {{ intro[1] }} 条</button>
    </div>
    <div class="pa-notes" v-if="v.comment">
      <p><b>可能原因</b> {{ v.hypothesis || '未研判' }}</p>
      <p><b>建议措施</b> {{ v.comment }}</p>
    </div>
    <p v-else>
      规则摘要：当前范围覆盖 {{ m.covered }} 站、{{ m.visits }} {{ r.unit }}，待确认原因
      {{ v.nature['待确认'] || 0 }} 条。未使用其他范围的研判。
    </p>
    <div v-if="station" class="pa-score">
      <b>授权基准 {{ num(station.base?.score ?? station.score) }} 分 · 排名 {{ station.rank || '未入榜' }}</b>
      <p v-if="station.base">
        基准：{{ station.base.n }} 条 / {{ station.base.visits }} {{ r.unit }} · 高危 {{ station.base.high }} 条 ·
        已整改 {{ station.base.fixed }} / {{ station.base.fixed + station.base.unable }} · 基准四分位
        {{ v.baseline.quartiles.map((x) => num(x, 2)).join(' / ') }} · 贡献
        {{ station.base.contributions?.map((x) => num(x)).join(' + ') || '无有效样本' }}
      </p>
      <button
        v-if="station.base"
        @click="
          w.open(
            'issue',
            { mode: 'offline', station: station.id, included: true },
            '该站授权基准 · 不含部门等临时筛选',
            true,
          )
        "
      >
        基准问题依据
      </button>
      <p>
        筛选样本试算 {{ num(station.score) }} 分 ｜ 密度 {{ num(station.density) }}（{{ m.n }} / {{ m.visits }}）得
        {{ num(station.densityScore) }} 分 · 高危 {{ m.high }} 条得 {{ num(station.severity) }} 分 · 整改
        {{ m.fixed }} / {{ m.fixed + m.unable }} 得 {{ num(station.rectScore) }} 分
      </p>
      <p>
        权重 {{ r.weights.join(' / ') }} % · 贡献
        {{ station.contributions?.map((x) => num(x)).join(' + ') || '无有效样本' }} · 四分位
        {{ v.sample.quartiles.map((x) => num(x, 2)).join(' / ') }}
      </p>
      <div class="pa-actions">
        <button @click="inspect()">查看问题</button><button @click="inspect('high', true)">高危依据</button
        ><button @click="inspect('', '', 'record')">检查量依据</button>
      </div>
    </div>
  </section>
  <div v-if="selected" class="pa-card">
    <div class="pa-row">
      <b>{{ selected }} · 小类</b><button @click="selected = ''">收起</button>
    </div>
    <div class="pa-actions">
      <button @click="inspect('big', selected)">全部 {{ v.big[selected] || 0 }}</button>
      <button
        v-for="p in r.paths.filter((p) => p.split('/')[1] === selected)"
        :key="p"
        @click="inspect('cause', p)"
      >
        {{ p.split('/')[2] }} {{ v.small[p.split('/')[2]] || 0 }}
      </button>
    </div>
  </div>
  <div class="pa-charts">
    <section class="pa-card" v-for="[t, items, key, type] in charts" :key="t">
      <div class="pa-row">
        <h3>{{ t }}</h3>
        <button @click="chartHit(key, '')">查看依据</button>
      </div>
      <Chart
        v-if="Object.values(items).some((x) => x != null)"
        :title="t"
        :items="items"
        :type="type"
        @hit="chartHit(key, $event)"
      />
      <div v-else class="pa-empty">当前范围无可用样本</div>
    </section>
  </div>
  <section v-if="topic === 4" class="pa-card">
    <div class="pa-row">
      <h3>顽固问题 · TOP 12</h3>
      <button @click="w.open('pair', {}, '复发初筛（含排除）', true)">逐对核验</button>
    </div>
    <p>
      反馈耗时 P25 / P50 / P75（天）：{{ v.timeQ.map((x) => num(x)).join(' / ') || '无样本' }}
      <button @click="inspect('timing', ['31–60天', '>60天'])">超过 30 天</button>
    </p>
    <button v-for="x in v.stubborn" :key="x.small" class="pa-entry" @click="inspect('small', x.small)">
      {{ x.small }} · {{ x.n }} 条 · {{ x.pairs }} 对 · 扩散 {{ x.sites }} / {{ m.covered }}（{{ pct(x.spread) }}）
    </button>
  </section>
  <section v-if="video" class="pa-card pa-combos">
    <h3>现场 / 视频对照 · 同期可比 {{ v.paired }} 站</h3>
    <p>
      按站问题数 Pearson 相关系数 {{ num(v.correlation, 3) }}。两种方式均有有效检查才纳入，含零问题站；不足 3
      站或无方差不计算，不代表因果。
    </p>
    <details>
      <summary>同站同项重复 {{ v.repeated.length }} 组 · {{ v.repeated.reduce((n, x) => n + x.n, 0) }} 条</summary>
      <button
        v-for="x in v.repeated"
        :key="x.station + x.content"
        class="pa-entry"
        @click="w.open('issue', { mode: 'online', station: x.station, content: x.content })"
      >
        {{ x.name }} · {{ x.content }} · {{ x.n }} 条
      </button>
    </details>
  </section>
  <section v-if="topic === 6" class="pa-card">
    <h3>特殊问题核查</h3>
    <p>
      标星仅表示原业务优秀问题。规则按禁止项或站级无法整改推荐；点击上方分类核对证据、典型性、影响与核查方向，人工选用后才进入案例。
    </p>
    <button @click="inspect()">从全部现场问题选取</button>
  </section>
  <section v-if="[2, 3, 5, 7].includes(topic)" class="pa-card">
    <div class="pa-row">
      <h3>{{ video ? '视频问题 TOP 15' : topic === 7 ? '亮点站点' : '站点排行' }}</h3>
      <div class="pa-actions">
        <button
          v-for="[key, label] in [
            ['rank', '综合'],
            ['density', '密度'],
            ['rect', '整改'],
            ['high', '高危'],
          ]"
          v-show="!video && topic !== 7"
          :key="key"
          @click="order(key)"
        >
          {{ label }} {{ sort === key ? (ascending ? '↑' : '↓') : '' }}
        </button>
      </div>
    </div>
    <p v-if="!video && topic !== 7">
      基准为全部授权站点，≥ {{ r.threshold }} 条参与排名 · 入榜 {{ v.baseline.eligible }} 站 ·
      {{ v.baseline.graded ? '并列跨界不授红绿' : '样本不足，暂停红绿评选' }}。点击分数查看分项。
    </p>
    <div class="pa-table">
      <DataTable
        name="profile" :items="ranking" v-model:page="page" :size="15"
        :sort-query="profileOrder" @sort="setProfileOrder"
        :fields="[
          ['name', '站点', 142],
          ['rank', '基准名次 / 分', 160],
          ['n', '现场 / 检查量', 135],
          ['density', '密度', 96],
          ['rect', '整改', 96],
          ['high', '高危', 96],
          ['video', '视频', 94],
          ['highlights', '亮点', 94]
        ]" v-slot="{ rows: gridRows }">
        <tbody>
          <tr v-for="s in gridRows" :key="s.id">
            <td>
              <button @click="stationClick(s.id)">{{ s.name }}</button>
            </td>
            <td>
              <button @click="stationClick(s.id)">
                {{ s.rank || '—' }} · {{ num(s.base?.score ?? s.score) }} {{ s.grade }}
              </button>
            </td>
            <td>{{ s.n }} / {{ s.visits }}</td>
            <td>{{ num(s.density) }}</td>
            <td>{{ pct(s.rect) }}</td>
            <td>{{ s.high }}</td>
            <td>
              <button @click="w.open('issue', { station: s.id, mode: 'online' }, s.name)">{{ s.video }}</button>
            </td>
            <td>
              <button @click="w.open('highlight', { station: s.id }, s.name)">{{ s.highlights }}</button>
            </td>
          </tr>
        </tbody>
      </DataTable>
    </div>
    <div class="pa-actions">
      <button :disabled="page === 1" @click="page--">上一页</button>{{ page }} /
      {{ Math.ceil(ranking.length / 15) || 1
      }}<button :disabled="page * 15 >= ranking.length" @click="page++">下一页</button>
    </div>
  </section>
  <div class="pa-notes" v-if="topic === 3">
    <section class="pa-card" v-for="color in ['绿', '红']" :key="color">
      <h3>{{ color === '绿' ? '标杆共性' : '风险帮带' }} · {{ v.cohorts[color].sites }} 站</h3>
      <p v-if="!v.cohorts[color].sites">当前基准或范围无符合条件的站点。</p>
      <template v-else>
        <p>
          {{
            color === '绿'
              ? '先核验高频问题对应的现场做法，不将低问题数直接当成优秀经验。'
              : '按以下高频维度与标杆站对照，优先核验整改和重复发生记录。'
          }}
        </p>
        <button
          v-for="(n, k) in v.cohorts[color].dim"
          :key="k"
          @click="w.open('issue', { mode: 'offline', station: v.cohorts[color].ids, dim: k }, k)"
        >
          {{ k }} · {{ n }} 条
        </button>
      </template>
    </section>
  </div>
  <section v-if="topic === 3" class="pa-card">
    <h3>片区综合 · 等权站均，不平均名次</h3>
    <button
      v-for="a in [...v.areas].sort((a, b) => b.score - a.score)"
      :key="a.area"
      class="pa-entry"
      @click="select('area', a.area)"
    >
      {{ a.area }} · {{ num(a.score) }} 分 / {{ a.samples }} 站 · 均密度 {{ num(a.density) }} · 均整改率
      {{ pct(a.rect) }} ·
      {{
        Object.entries(a.grades)
          .map(([k, n]) => k + n)
          .join(' / ')
      }}
    </button>
  </section>
</template>
