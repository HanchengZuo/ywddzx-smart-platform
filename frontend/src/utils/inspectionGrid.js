const common = ['id', 'month', 'time', 'station', 'region', 'station_manager', 'inspector', 'inspection_table_name']
const issueFields = [...common, 'standard_id', 'internal_standard_id', 'rectification_at', 'review_at',
  'review_result', 'rectification_result', 'excellent', 'audit']
const widths = { id: 86, time: 172, station_manager_phone: 160, inspector_phone: 160, description: 300,
  inspection_table_name: 200, audit: 150, action: 158, excellent: 98, status: 160, standard_id: 138,
  internal_standard_id: 200, review_at: 172, rectification_at: 172, rectification_photo: 154 }

export function inspectionFields(visible, manage, photoList = false) {
  const fields = visible.slice()
  if (manage) {
    const index = fields.findIndex(f => f.key === 'excellent')
    fields.splice(index < 0 ? fields.length : index, 0, { key: 'action', label: '操作' })
  }
  return fields.map(f => ({
    ...f, width: Math.max(widths[f.key] || 0, f.width || 142),
    min: ['action', 'audit', 'status'].includes(f.key) ? 128 : f.key === 'id' ? 72 : 104,
    sortable: photoList ? common.includes(f.key) || f.key === 'status' : issueFields.includes(f.key)
  }))
}
