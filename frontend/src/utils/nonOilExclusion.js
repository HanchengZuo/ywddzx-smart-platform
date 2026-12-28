import { splitStandardIds } from './standardIdFilters.js'

export function previewExclusion(issues, selected, rawIds, rawKeywords) {
  const ids = new Set(splitStandardIds(rawIds))
  const keywords = [...new Set(rawKeywords.split(/[\r\n\t,，、;；]+/)
    .map(value => value.trim().toLowerCase()).filter(Boolean))]
  const matches = []
  const removeIds = []
  const active = Boolean(ids.size || keywords.length)
  if (active) {
    for (const item of issues) {
      const codes = [item.external_standard_id, ...(item.internal_standard_ids || [])]
        .filter(code => code != null && ids.has(String(code).toUpperCase()))
      const description = (item.description || '').toLowerCase()
      const keyword = keywords.find(word => description.includes(word))
      if (!codes.length && !keyword) continue
      const id = Number(item.issue_id)
      const included = selected.has(id)
      if (included) removeIds.push(id)
      matches.push({ item, codes, keyword, included })
    }
  }
  return { active, matches, removeIds, idCount: ids.size, keywordCount: keywords.length }
}
