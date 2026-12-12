const previewLabels = ['评分项', '检查内容', '检查项目', '检查项', '内容', '检查评比标准', '评价条款', '规范要求', '检查主题', '项目']
const contextLabels = ['检查主题', '检查内容', '检查项', '项目', '类别', '序号']
const longLabels = /依据|规范要求|评分说明|评分标准|评比标准|评价条款|条款解释/

export function getStandardValue(item, fieldKey) {
  return String(item?.[fieldKey] ?? '').trim()
}

export function isLongStandardField(field, value = '') {
  return Boolean(field.is_long_text) || longLabels.test(field.field_label) ||
    value.length > 48 || /[\r\n]/.test(value)
}

export function presentChecklistStandard(item, fields) {
  const details = fields.map((field) => {
    const value = getStandardValue(item, field.field_key)
    return { key: field.field_key, label: field.field_label, value, wide: isLongStandardField(field, value) }
  })
  const filled = details.filter(({ value }) => value)
  const byPriority = (labels, candidates) => labels
    .map((label) => candidates.find((entry) => entry.label === label))
    .find(Boolean)
  const preview = byPriority(previewLabels, filled) ||
    filled.find(({ value }) => /[^\d.,\s]/.test(value)) || filled[0]
  const context = byPriority(contextLabels, filled.filter((entry) => entry.value !== preview?.value))
  const status = item.standard_enabled === false
    ? { label: '已停用', key: 'disabled' }
    : item.is_active === false
      ? { label: '版本未启用', key: 'historical' }
      : { label: '已启用', key: 'enabled' }

  return { item, details, preview, context, status }
}
