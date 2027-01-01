import { splitStandardIds, standardIdSummary } from './standardIdFilters.js'

export const filterValues = (value) => (Array.isArray(value) ? value : [value])
  .filter((item) => item !== null && item !== undefined && String(item).trim() !== '')
  .map((item) => String(item).trim())

const equivalent = (left, right) => JSON.stringify([...filterValues(left)].sort()) === JSON.stringify([...filterValues(right)].sort())

export const checklistModeLabels = { offline: '现场', online: '视频' }
const valueLabels = {
  checklistMode: checklistModeLabels,
  returns: { returned: '仅退回重办' },
  excellent: { starred: '已点亮优秀问题', unstarred: '未点亮优秀问题' },
  auditStatus: { approved: '审核通过', rejected: '审核否决' },
  signStatus: { signed: '已验收（全部方式）', pending: '待签名验收', automatic: '系统超时自动验收', manual: '人工签名验收', ready_to_sign: '可立即签名' },
  completionStatus: { completed: '已确认完成', pending: '待检查人确认', mine_pending: '待我确认' }
}

export const buildFilterSummary = (definitions, draft, applied = draft) => definitions.map(([key, label]) => {
  const dateRange = (source) => [source.dateFrom || '', source.dateTo || '']
  const isId = ['issueId', 'id', 'standardId', 'internalStandardId'].includes(key)
  const read = source => key === 'dateRange' ? dateRange(source) : isId ? splitStandardIds(source[key]) : source[key]
  const raw = read(draft)
  const previous = read(applied)
  const display = (value) => {
    if (isId) return standardIdSummary(value)
    if (key === 'dateRange') {
      return value.some(Boolean) ? `${value[0] || '不限开始'} 至 ${value[1] || '不限结束'}` : ''
    }
    return filterValues(value).map((item) => valueLabels[key]?.[item] || item).join('、')
  }
  // Date endpoints are ordered; moving a boundary must not compare as a set.
  const changed = key === 'dateRange' ? JSON.stringify(raw) !== JSON.stringify(previous) : !equivalent(raw, previous)
  return {
    key, label, value: display(raw), applied: display(previous), changed,
    state: changed ? 'pending' : filterValues(raw).length ? 'set' : 'empty'
  }
})
