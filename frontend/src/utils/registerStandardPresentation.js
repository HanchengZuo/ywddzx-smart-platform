import { standardNumber } from './standardNumber.js'

export function getCandidateRelevance(confidence) {
  const grade = String(confidence ?? '').trim().replace(/相关性?$/, '')
  switch (grade) {
    case '高': return { label: '高相关', level: 3 }
    case '中': return { label: '中相关', level: 2 }
    case '低': return { label: '低相关', level: 1 }
    default: return { label: '相关性未标注', level: 0 }
  }
}

export const getRegisterStandardLabel = (standard) =>
  `${standardNumber(standard?.standard_id)}｜${standard?.inspection_table_display_name || standard?.inspection_table_name || '未关联外部检查表'}`

export const getRegisterStandardPreview = (standard) => {
  // An empty visible-field projection must never fall back to hidden full details.
  return String(standard?.register_display_text || '').replace(/\\n/g, '\n').trim() || '未设置登记展示字段'
}
