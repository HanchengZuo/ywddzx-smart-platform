import { splitStandardIds, standardIdFilters, standardIdParams } from './standardIdFilters.js'
export const emptyRectificationFilters = () => ({
  id: '', region: '', station: '', inspectionTableName: '', standardId: '', internalStandardId: '', returns: ''
})
export const reviewFilterDefinitions = [
  ['id', '问题ID'], ['month', '检查月度'], ['dateRange', '检查时间范围'],
  ['region', '站点所属地'], ['station', '站点名称'], ['stationManager', '站点负责人'],
  ['inspector', '检查人员'], ['checklistMode', '检查方式'], ['inspectionTableName', '检查表'], ...standardIdFilters,
  ['standardDetail', '规范详情'], ['description', '问题描述'], ['rectificationResult', '站点整改结果']
]
export const emptyReviewFilters = () => ({ id: '', month: '', dateFrom: '', dateTo: '', region: [], station: [], stationManager: '', inspector: [], checklistMode: '', inspectionTableName: [], standardId: '', internalStandardId: '', standardDetail: '', rectificationResult: '', description: '', keyword: '' })
export const mobileReviewFilterDefinitions = [
  ...reviewFilterDefinitions.filter(([key]) => ['id', 'station', 'checklistMode', 'inspectionTableName', 'standardId', 'internalStandardId', 'rectificationResult'].includes(key)),
  ['keyword', '关键词搜索']
]
const copySelection = value => Array.isArray(value) ? [...value] : value ? [value] : []
export const mobileReviewFilters = filters => ({
  ...emptyReviewFilters(), id: filters.id || '', station: copySelection(filters.station), checklistMode: filters.checklistMode || '',
  standardId: filters.standardId || '', internalStandardId: filters.internalStandardId || '',
  inspectionTableName: copySelection(filters.inspectionTableName), rectificationResult: filters.rectificationResult || '', keyword: String(filters.keyword || '').trim(),
})
export const reviewRequestParams = (filters, page = 1, pageSize = 20) => ({
  page, page_size: pageSize, issue_id: splitStandardIds(filters.id).join(','), month: filters.month,
  date_from: filters.dateFrom, date_to: filters.dateTo,
  regions: JSON.stringify(filters.region || []), stations: JSON.stringify(filters.station || []),
  inspectors: JSON.stringify(filters.inspector || []), checklist_mode: filters.checklistMode,
  inspection_tables: JSON.stringify(filters.inspectionTableName || []),
  rectification_result: filters.rectificationResult, ...standardIdParams(filters),
  standard_detail: filters.standardDetail, station_manager: filters.stationManager, issue_description: filters.description,
})
const text = value => String(value ?? '').trim().toLowerCase()
const contains = (value, query) => !text(query) || text(value).includes(text(query))
const selected = (value, query) => Array.isArray(query) ? !query.length || query.includes(value) : contains(value, query)
const tableSelected = (item, query) => {
  const choices = copySelection(query)
  return !choices.length || choices.some(value => / · v[1-9]\d*$/.test(value)
    ? value === `${item.inspection_table_name} · v${item.version_number}`
    : contains(item.inspection_table_name, value))
}
export function standardIdSelections(filters) {
  return {
    issue: new Set(splitStandardIds(filters.id)),
    external: new Set(splitStandardIds(filters.standardId)),
    internal: new Set(splitStandardIds(filters.internalStandardId)),
  }
}
export function matchesMyIssue(item, filters, ids = standardIdSelections(filters)) {
  const date = String(item.time || '').slice(0, 10)
  return (!ids.issue.size || ids.issue.has(String(item.id)))
    && (!filters.month || item.month === filters.month)
    && (!filters.dateFrom || date >= filters.dateFrom) && (!filters.dateTo || date <= filters.dateTo)
    && selected(item.region, filters.region) && selected(item.station, filters.station)
    && tableSelected(item, filters.inspectionTableName) && selected(item.inspector, filters.inspector)
    && contains(item.station_manager, filters.stationManager)
    && (!ids.external.size || ids.external.has(String(item.standard_id ?? '')))
    && (!ids.internal.size || item.internal_standards?.some(card => ids.internal.has(card.code.toUpperCase())))
    && contains(`${item.standard_detail_text || ''} ${item.internal_standard_detail_text || ''}`, filters.standardDetail)
    && (!filters.rectificationResult || (['站级无法整改', '站经无法整改', '站级无法完成整改', '站经理无法整改'].includes(item.rectification_result) ? '站级无法整改' : item.rectification_result) === filters.rectificationResult)
    && contains(item.description, filters.description)
}
