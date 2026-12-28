export const standardIdFilters = [['standardId', '外部规范ID'], ['internalStandardId', '内部规范ID']]

export function splitStandardIds(value) {
  const ids = String(value ?? '').toUpperCase().split(/[\s,，、;；]+/).filter(Boolean)
  if (ids.length > 1 && /^(?:内部|外部)?规范ID$/.test(ids[0])) ids.shift()
  return [...new Set(ids)]
}

export function standardIdParams(filters) {
  return {
    standard_id: splitStandardIds(filters.standardId).join(','),
    internal_standard_id: splitStandardIds(filters.internalStandardId).join(','),
  }
}

export function standardIdSummary(ids) {
  return ids.length > 4 ? ids.slice(0, 3).join('、') + ' 等 ' + ids.length + ' 个' : ids.join('、')
}

// Excel columns can exceed browser or proxy URL limits. Keep single-ID links compatible.
export function requestIssuePage(client, path, params, signal) {
  const batch = params.standard_id?.includes(',') || params.internal_standard_id?.includes(',')
  return batch ? client.post(path + '/query', params, { signal }) : client.get(path, { params, signal })
}
