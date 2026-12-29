import { standardNumber } from './standardNumber.js'

import { splitStandardIds } from './standardIdFilters.js'

export function exclusionRules(rawIds, rawKeywords) {
  const words = rawKeywords.split(/[\r\n\t,，、;；]+/).map(word => word.trim()).filter(Boolean)
  return { ids: splitStandardIds(rawIds), keywords: [...new Map(words.map(word => [word.toLowerCase(), word])).values()] }
}

export function previewExclusion(issues, selected, rawIds, rawKeywords) {
  const rules = exclusionRules(rawIds, rawKeywords)
  const ids = new Set(rules.ids)
  const keywords = rules.keywords.map(word => word.toLowerCase())
  const matches = []
  const removeIds = []
  const active = Boolean(ids.size || keywords.length)
  if (active) {
    for (const item of issues) {
      const codes = [item.external_standard_id, ...(item.internal_standard_ids || [])]
        .filter(code => code != null && ids.has(standardNumber(code).toUpperCase()))
      const description = (item.description || '').toLowerCase()
      const keyword = keywords.find(word => description.includes(word))
      if (!codes.length && !keyword) continue
      const id = Number(item.issue_id)
      const included = selected.has(id)
      if (included) removeIds.push(id)
      matches.push({ item, codes, keyword, included })
    }
  }
  return { rules, active, matches, removeIds, idCount: ids.size, keywordCount: keywords.length }
}
