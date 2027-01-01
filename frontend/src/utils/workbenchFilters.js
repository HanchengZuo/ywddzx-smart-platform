const stages = new Map([['waiting', '待确认'], ['audit', '待审核'], ['progress', '待整改'], ['follow', '待复核']])

// These are ordinary editable list filters, not access-control parameters.
export function workbenchFilters(list, { work, tables, regions }) {
  const names = [...new Set([].concat(tables || []).filter(t => typeof t === 'string' && t))]
  if (list === 'issues' && stages.has(work)) {
    return { month: '', inspectionTableName: names, status: [stages.get(work)],
      region: [].concat(regions || []).filter(Boolean) }
  }
  if (list === 'highlights' && work === 'highlight') return { status: 'pending', table: names }
  if (list === 'records') {
    if (work === 'mine_pending') return { dateFrom: '', dateTo: '', completionStatus: work }
    if (work === 'ready_to_sign') return { dateFrom: '', dateTo: '', signStatus: work }
  }
  return {}
}
