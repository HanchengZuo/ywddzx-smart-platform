import { standardNumber } from './standardNumber.js'

export const libraryWire = 'library-v1'

// The API shares the large reference texts and tag definitions across all rows.
export function unpackLibrary(data) {
  if (data.wire !== libraryWire) return data
  const tags = new Map(data.tag_groups.flatMap(group => group.tags.map(tag => [tag.id, tag])))
  const external = new Map(data.externals.map(row => [row.external_standard_id, {
    ...row, external_inspection_table_id: row.inspection_table_id
  }]))
  const items = data.items.map(row => {
    const custom = row.custom_tag_ids.map(id => tags.get(id))
    return {
      ...row,
      custom_tags: custom,
      tags: custom.concat(row.system_tag_ids.map(id => data.system_tags[id])),
      linked_externals: row.external_ids.map(id => external.get(id) || { external_standard_id: id })
    }
  })
  return { ...data, items }
}

function ownersByExternalId(items) {
  const owners = new Map()
  for (const item of items) {
    for (const key of new Set(item.linked_externals.map(link => String(link.external_standard_id)))) {
      if (!owners.has(key)) owners.set(key, [])
      owners.get(key).push(item)
    }
  }
  return owners
}

export function pickerCandidates(externals, items) {
  const owners = ownersByExternalId(items)
  return externals.filter(item => item.is_active !== false && item.standard_enabled !== false)
    .map(item => {
      const peers = (owners.get(String(item.external_standard_id)) || [])
        .map(({ id, internal_standard_id, content }) => ({ id, internal_standard_id, content }))
      return {
        ...item, linked_internals: peers,
        linked_internal_standard_id: peers.map(peer => peer.internal_standard_id).join('、')
      }
    })
}

// Unlike the registration picker, the reader includes every edition and archived binding.
export function externalLibrary(externals, items, unbound = []) {
  const owners = ownersByExternalId(items)
  const records = new Map((externals || []).map(row => [String(row.external_standard_id), row]))
  for (const row of unbound || []) {
    const key = String(row.external_standard_id)
    records.set(key, { ...records.get(key), ...row })
  }
  // Older API responses contain the external records only inside each internal standard.
  for (const item of items) {
    for (const link of item.linked_externals) {
      const key = String(link.external_standard_id)
      if (!records.has(key)) records.set(key, link)
    }
  }
  return Array.from(records, ([key, row]) => ({
    ...row,
    id: row.external_standard_id,
    inspection_table_id: row.inspection_table_id ?? row.external_inspection_table_id,
    standard_detail_text: row.standard_detail_text || row.original_fields
      ?.filter(field => field.value != null && field.value !== '')
      .map(field => field.label + '：' + field.value).join('\n') || '',
    linked_internals: owners.get(key) || []
  })).sort((a, b) => a.external_standard_id - b.external_standard_id)
}

export function externalVersion(row) {
  return [row.version_number ? 'V' + row.version_number : '版本未记录', row.version_name].filter(Boolean).join(' · ')
}

export function externalState(row) {
  if (row.is_active) return '启用中'
  const reasons = []
  if (row.table_active === false) reasons.push('检查表停用')
  if (row.version_number && row.version_number !== row.active_version_number) {
    reasons.push(row.active_version_number && row.version_number < row.active_version_number ? '历史版本' : '版本未启用')
  }
  if (row.standard_enabled === false) reasons.push('规范停用')
  return reasons.join(' · ') || (row.is_active === false ? '未启用' : '状态未记录')
}

export function externalSearchIndex(rows) {
  return rows.map(row => [
    standardNumber(row.external_standard_id), row.inspection_table_name, externalVersion(row), row.standard_detail_text,
    ...row.linked_internals.map(item => [
      item.internal_standard_id, item.content,
      ...(item.custom_tags || []).map(tag => tag.group_name + ' ' + tag.tag_name)
    ].join(' '))
  ].join(' ').toLowerCase())
}

export function distinctInternals(rows) {
  const byId = new Map()
  for (const row of rows) {
    for (const owner of row.linked_internals) byId.set(owner.id, owner)
  }
  return [...byId.values()]
}

export const groupKey = group => String(group.id || group.group_type || group.group_name)

export function libraryFilterOptions(items, groups, sorted = false) {
  const buckets = new Map(groups.map(group => [group.group_name, new Map()]))
  for (const item of items) {
    for (const tag of item.tags) {
      const bucket = buckets.get(tag.group_name)
      const key = tag.tag_key || tag.tag_name
      if (bucket && key && !bucket.has(key)) bucket.set(key, tag)
    }
  }
  const collator = sorted && new Intl.Collator('zh-Hans-CN')
  return Object.fromEntries(groups.map(group => {
    const values = [...buckets.get(group.group_name).values()]
    if (sorted) values.sort((a, b) => collator.compare(a.tag_name, b.tag_name))
    return [groupKey(group), values]
  }))
}

// Build the text index on the first search, not on every keypress or page load.
export function librarySearchIndex(items, includeDetail = false) {
  return items.map(item => [
    item.internal_standard_id, item.content,
    ...item.tags.map(tag => tag.group_name + ' ' + tag.tag_name),
    ...item.linked_externals.map(link => [
      standardNumber(link.external_standard_id), link.inspection_table_name,
      includeDetail ? link.standard_detail_text : ''
    ].join(' ').trim())
  ].join(' ').toLowerCase())
}
