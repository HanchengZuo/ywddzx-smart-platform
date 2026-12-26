import axios from 'axios'
import { computed, reactive, ref, watch, onBeforeUnmount } from 'vue'

export const num = (n, d = 1) => (n == null ? '无样本' : Number(n.toFixed(d)))
export const pct = (n) => (n == null ? '无样本' : num(n * 100) + '%')
export const states = {
  preview: '草稿预览',
  running: '生成中',
  partial: '部分待确认',
  failed: '生成失败',
  ready: '已完成',
}
export const kinds = {
  issue: '问题',
  record: '巡检记录与批次',
  highlight: '亮点',
  standard: '外部规范与标签',
  pair: '复发对',
  station: '站点',
  summary: '管理研判',
}
export const topics = [
  '点亮上海',
  '总体概览',
  '管理画像',
  '排行中心',
  '深度分析',
  '视频巡检',
  '特殊问题',
  '现场亮点',
]
export const period = (start, end) => {
  const list = []
  if (!start || !end) return list
  for (let m = start; m <= end && list.length < 600; ) {
    list.push(m)
    const [y, k] = m.split('-').map(Number)
    m = k === 12 ? y + 1 + '-01' : y + '-' + String(k + 1).padStart(2, '0')
  }
  return list
}
export function workspace() {
  const initial = new Date().toLocaleDateString('sv-SE', { timeZone: 'Asia/Shanghai' }).slice(0, 7)
  const info = ref({}),
    months = ref([]),
    tab = ref(0),
    topic = ref(0),
    plan = ref(null),
    report = ref(null),
    view = ref(null)
  const error = ref(''),
    loading = ref(0),
    history = ref([]),
    audit = ref([]),
    changes = ref(null),
    job = ref(null)
  const filters = ref({}),
    drawer = ref(null),
    editor = ref(null),
    stage = ref(null),
    message = ref(''),
    theater = ref(false)
  const can = (k) => info.value.rights?.includes(k)
  const tabs = computed(() => ['画像看板', '数据来源', '规范与归因', '分析过程', '指标与规则', '生成与历史'])
  let generation = 0,
    drillId = 0,
    filterId = 0,
    timer
  const live = computed(
    () =>
      report.value &&
      report.value.signature === plan.value?.signature &&
      (!report.value.id || report.value.id === plan.value?.hit?.id),
  )
  async function call(op, data = {}, blob = false) {
    loading.value++
    error.value = ''
    try {
      const res = await axios.post(
        '/api/operations/panorama/' + op,
        { months: months.value, ...data },
        blob ? { responseType: 'blob' } : {},
      )
      return res.data
    } catch (e) {
      error.value = e.response?.data?.error || '请求失败，请检查权限或稍后再试。'
      return null
    } finally {
      loading.value--
    }
  }
  function reset() {
    filterId++
    drillId++
    clearTimeout(timer)
    filters.value = {}
    report.value = null
    view.value = null
    drawer.value = null
    editor.value = null
    job.value = null
    changes.value = null
    stage.value = null
  }
  async function load(id, token = generation) {
    const data = await call(id ? 'open' : 'preview', { id })
    if (!data || token !== generation) return
    reset()
    report.value = data
    view.value = data.board
  }
  async function check(selection = months.value) {
    const selected = [...new Set(selection)].sort()
    if (!selected.length) {
      error.value = '请至少选择一个月'
      return
    }
    const token = ++generation
    reset()
    plan.value = null
    months.value = selected
    history.value = []
    audit.value = []
    const p = await call('plan')
    if (!p || token !== generation) return
    plan.value = p
    if (p.hit?.state === 'running') return poll(p.hit.id, token)
    if (p.hit) await load(p.hit.id, token)
    if (tab.value === 5) await historyPage()
  }
  async function init() {
    const d = await call('directory')
    if (d) {
      info.value = d
      await check([d.months[0] || initial])
    }
  }
  async function apply(next) {
    if (!report.value) return
    const token = ++filterId
    const data = await call('filter', { id: report.value.id, filters: next })
    if (data && token === filterId) {
      filters.value = next
      view.value = data
    }
  }
  async function poll(id, token) {
    const status = await call('status', { id })
    if (!status || token !== generation) return
    job.value = status
    if (status.state === 'running') timer = setTimeout(() => poll(id, token), 2000)
    else if (status.state === 'failed') {
      error.value = '生成中断，原成稿仍可查看。请重新检查计划后重试。'
      job.value = null
      plan.value.hit = null
    } else {
      await check()
      if (plan.value?.hit?.id !== id && token + 1 === generation) {
        message.value = '任务期间输入已变化，请在历史中回看本次版本。'
      } else message.value = '已打开 V' + id
    }
  }
  async function generate(paid = false, force = '') {
    if (force && !confirm('仅重做 ' + force + '，旧版本将保留。继续？')) return
    if (
      paid &&
      !confirm(
        '将调用模型，可能产生费用。' +
          (force
            ? '本次重做一项，请确认已核对上次计费情况。'
            : '预计最多 ' + (plan.value.progress.remaining || 0) + ' 项，是否继续？'),
      )
    )
      return
    const token = generation
    const j = await call('start', { signature: plan.value.signature, paid, force, confirm: force })
    if (j && token === generation) {
      drawer.value = null
      await poll(j.id, token)
    }
  }
  async function historyPage(page = 1) {
    const d = await call('history', { page })
    if (d) history.value = d.items
    if (can('detail')) {
      const log = await call('audit', { page })
      if (log) audit.value = log.items
    }
  }
  async function compare(other) {
    changes.value = await call('compare', { other, id: report.value.id })
  }
  async function search(page = 1) {
    const d = drawer.value
    const token = ++drillId
    const result = await call('detail', { ...d.query, page, id: report.value.id })
    if (result && token === drillId && d === drawer.value) Object.assign(d, result, { page, selected: [] })
  }
  function open(kind = 'issue', f = {}, title = '', all = false) {
    if (!can('detail')) {
      message.value = '未获追溯明细权限'
      return
    }
    drawer.value = {
      title: title || kinds[kind],
      query: { kind, filters: { cause: '', ...(all ? {} : { ...filters.value, included: true }), ...f } },
      items: [],
      selected: [],
      page: 1,
      total: 0,
    }
    search()
  }
  function modify(change, label) {
    editor.value = { change, label, reason: '', result: null }
  }
  async function submit(save = false) {
    const e = editor.value
    const applied = filters.value
    const result = await call('edit', {
      ...e.change,
      reason: e.reason,
      rev: plan.value.rev,
      signature: plan.value.signature,
      id: report.value?.id,
      save,
      confirmed: e.result?.signature,
    })
    if (!result) return
    if (!save) {
      e.result = result
      return
    }
    message.value = '已保存到草稿；生成后才会更新成稿。'
    await check()
    if (!report.value) await load(null)
    if (Object.keys(applied).length) await apply(applied)
  }
  async function download() {
    const blob = await call('export', { id: report.value.id, filters: filters.value }, true)
    if (!blob) return
    const a = document.createElement('a')
    a.href = URL.createObjectURL(blob)
    a.download = '全景画像-V' + report.value.id + '.html'
    a.click()
    setTimeout(() => URL.revokeObjectURL(a.href), 1000)
  }
  watch(tab, (n) => {
    if (n === 5) historyPage()
  })
  onBeforeUnmount(() => {
    generation++
    clearTimeout(timer)
  })
  return reactive({
    info,
    initial,
    months,
    tab,
    tabs,
    topic,
    plan,
    report,
    view,
    job,
    filters,
    live,
    loading,
    error,
    message,
    can,
    history,
    audit,
    changes,
    drawer,
    editor,
    stage,
    theater,
    init,
    check,
    load,
    apply,
    generate,
    historyPage,
    compare,
    search,
    open,
    modify,
    submit,
    download,
  })
}
