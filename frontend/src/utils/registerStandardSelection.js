export const MAX_SELECTED_STANDARDS = 100
export const isInspectionMode = mode => mode === 'offline' || mode === 'online'

export function registrationDefaults(preferences, mobile, taskTable) {
  const saved = preferences?.registration_mode
  const desktopMode = isInspectionMode(saved) || ['highlight', 'panorama'].includes(saved) ? saved : 'offline'
  return {
    mode: isInspectionMode(taskTable?.checklist_mode) ? taskTable.checklist_mode : mobile ? 'offline' : desktopMode,
    referenceMode: preferences?.reference_mode === 'ai' ? 'ai' : 'manual',
  }
}

export function isRegisterDraftEmpty(data) {
  const form = data?.form || {}
  const description = String(form.description || '').trim()
  const hasText = description && !(form.mode === 'panorama' && description === '便利店全景')
  const tableInput = form.hasIssue === 'no' || form.mode === 'highlight' || form.isHighlight
  return !hasText && !data?.image && !form.standardIds?.length && !form.standardId &&
    !data?.standardSearch?.trim() && !(tableInput && (form.inspectionTableId || data?.tableSearch?.trim()))
}

export function registrationTables(tables, mode) {
  return tables.filter(t => t.is_active !== false && (mode === 'highlight' || t.checklist_mode === mode))
}

export function registrationCatalog(catalog, tables, mode) {
  if (!isInspectionMode(mode)) return []
  const ids = new Set(registrationTables(tables, mode).map(t => String(t.id)))
  const items = []
  for (const item of catalog) {
    if (item.is_active === false || item.standard_enabled === false) continue
    if (!item.internal_standard_id) {
      if (ids.has(String(item.inspection_table_id))) items.push(item)
      continue
    }
    const links = (item.linked_externals || []).filter(link => ids.has(String(link.external_inspection_table_id)))
    if (!links.length) continue
    // System tags also contain IDs and names from other tables. Search only scoped links.
    items.push({
      ...item, linked_externals: links, tags: item.custom_tags || [], system_tags: [],
      inspection_table_name: [...new Set(links.map(link => link.inspection_table_name).filter(Boolean))].join('、'),
    })
  }
  return items
}

export function registrationDraftMode(form, tables, catalog) {
  if (isInspectionMode(form.mode) || ['highlight', 'panorama'].includes(form.mode)) return form.mode
  if (form.isHighlight) return 'highlight'
  const table = tables.find(t => String(t.id) === String(form.inspectionTableId))
  if (table && isInspectionMode(table.checklist_mode)) return table.checklist_mode
  const ids = restoreStandardIds(form, catalog)
  if (ids.length) {
    const offline = registrationCatalog(catalog, tables, 'offline')
    const online = registrationCatalog(catalog, tables, 'online')
    if (restoreStandardIds(form, online).length > restoreStandardIds(form, offline).length) return 'online'
  }
  return 'offline'
}
export const standardCode = standard => String(standard?.internal_standard_id || standard?.standard_id || '').trim()
export const isStandardSelected = (ids, standard) => ids.includes(standardCode(standard))
export const toggleStandardId = (ids, standard) => {
  const id = standardCode(standard)
  if (!id) return [...ids]
  if (ids.includes(id)) return ids.filter(value => value !== id)
  if (ids.length >= MAX_SELECTED_STANDARDS) throw new Error(`一次最多选择${MAX_SELECTED_STANDARDS}条规范。`)
  return [...ids, id]
}
export const buildRegistrationSelections = standards => standards.map(standard => standard.internal_standard_id
  ? { internal_standard_id: standardCode(standard) }
  : { standard_id: standardCode(standard), inspection_table_id: String(standard.inspection_table_id || '') })
export const registrationIssueCount = standards => new Set(standards.flatMap(standard => standard.internal_standard_id
  ? (standard.linked_externals || []).map(link => String(link.external_standard_id))
  : [standardCode(standard)])).size
export const restoreStandardIds = (form, catalog) => {
  const ids = Array.isArray(form?.standardIds) ? form.standardIds : form?.standardId ? [form.standardId] : []
  const available = new Set(catalog.map(standardCode))
  return [...new Set(ids.map(id => String(id).trim()).filter(id => available.has(id)))].slice(0, MAX_SELECTED_STANDARDS)
}
