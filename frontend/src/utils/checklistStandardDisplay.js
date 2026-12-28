const longLabels = /依据|规范要求|评分说明|评分标准|评比标准|评价条款|条款解释/
const isDetailOnlyField = (field) => Boolean(field.is_long_text) || longLabels.test(field.field_label)

export function getStandardValue(item, fieldKey) {
  return String(item?.[fieldKey] ?? '').trim()
}

export function isLongStandardField(field, value = '') {
  return isDetailOnlyField(field) || value.length > 48 || /[\r\n]/.test(value)
}

export function presentChecklistStandard(item, fields) {
  const summary = []
  const details = fields.map((field) => {
    const value = getStandardValue(item, field.field_key)
    const entry = { key: field.field_key, label: field.field_label, value, wide: isLongStandardField(field, value) }
    if (field.is_register_visible !== false && !isDetailOnlyField(field)) summary.push(entry)
    return entry
  })
  const status = item.table_active === false
    ? { label: '整表已停用', key: 'disabled' }
    : item.standard_enabled === false
      ? { label: '已停用', key: 'disabled' }
      : item.is_active === false
        ? { label: '版本未启用', key: 'historical' }
        : { label: '已启用', key: 'enabled' }

  return { item, details, summary, status }
}
