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

export function pickerCandidates(externals, items) {
  const owners = new Map()
  for (const { id, internal_standard_id, content, linked_externals } of items) {
    for (const link of linked_externals) {
      const key = link.external_standard_id
      if (!owners.has(key)) owners.set(key, [])
      owners.get(key).push({ id, internal_standard_id, content })
    }
  }
  return externals.filter(item => item.is_active !== false && item.standard_enabled !== false)
    .map(item => {
      const peers = owners.get(item.external_standard_id) || []
      return {
        ...item, linked_internals: peers,
        linked_internal_standard_id: peers.map(peer => peer.internal_standard_id).join('、')
      }
    })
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
      link.external_standard_id, link.inspection_table_name,
      includeDetail ? link.standard_detail_text : ''
    ].join(' ').trim())
  ].join(' ').toLowerCase())
}
