import { isAreaRole, isAreaSpecialist } from './roles.js'

export function cockpitScopeRows(account, tables, template = false) {
  const { role, permissions = {}, station_id, station_name } = account
  if (role === 'root') return [{ label: '全部业务', value: '全部站点 · 全部检查表' }]
  const station = station_name || (station_id ? '站点 ID：' + station_id : '未绑定站点，暂无数据')
  if (role === 'station_manager') return [
    { label: '站点范围', value: template ? '仅限各账号绑定的本站' : station },
    { label: '统计范围', value: '全部历史至今 · 现场巡检按月合并站次' },
    { label: '审核前', value: '待确认、待审核仅展示数量，不展示问题明细' },
  ]
  return ['issue', 'record'].map(kind => {
    const issue = kind === 'issue'
    const label = issue ? '问题与亮点' : '巡检记录'
    const suffix = issue ? 'issues' : 'records'
    const regionKey = 'limit_' + kind + '_station_region_scope'
    const tableKey = 'limit_' + kind + '_inspection_table_scope'
    let value
    if (permissions[regionKey]) {
      const regions = account.station_region_scope_values?.[isAreaSpecialist(role) ? 'limit_issue_station_region_scope' : regionKey]
      value = template && isAreaRole(role) ? '账号绑定的管辖片区' : regions?.join('、') || '未配置有效片区'
    } else if (permissions['view_all_inspection_' + suffix]) {
      value = '全部站点'
    } else if (permissions['view_own_inspection_' + suffix] && (template || station_id)) {
      value = (template ? '账号绑定站点' : station) + (issue ? '及本人检查' : '')
    } else {
      value = issue ? '仅本人检查' : '无巡检记录查看权限'
      if (!issue) return { label, value }
    }
    if (!permissions[tableKey] || isAreaSpecialist(role)) return { label, value, scope: '全部检查表' }
    const ids = account.inspection_table_scope_ids?.[tableKey] || []
    const names = ids.map(id => tables.find(t => String(t.id) === String(id))?.table_name || '检查表 ID：' + id)
    return { label, value, scope: names.join('、') || '未配置有效检查表' }
  })
}

export function operationsScopeLabel(scope, options = []) {
  if (!scope.station_id) return scope.region || '全部可见片区'
  const group = options.find((row) => row.region === scope.region)
  const station = group?.stations.find((row) => String(row.id) === String(scope.station_id))
  return `${scope.region || '站点'} / ${station?.name || `站点 #${scope.station_id}`}`
}
