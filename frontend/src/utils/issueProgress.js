const usual = ['登记', '确认', '审核', '验收', '整改', '复核', '办结']
const appeal = [...usual.slice(0, 4), '申诉', '初审', '终审']
const audit = usual.slice(0, 3)

// Milestones describe the current route, not a percentage or a record of past actions.
const stages = {
  confirm: [1, '检查人确认', '当前检查人确认后，本条问题即可审核，无需等待同表其他人。'],
  audit: [2, '问题审核', '检查人已确认。审核通过后等待整张检查表具备验收条件，否决则销毁。'],
  record_confirm: [3, '同表待确认', '本条问题已通过审核。同表仍有检查人未确认，暂不能签名。', 'hold'],
  record_audit: [3, '同表待审核', '本条问题已通过审核。同表仍有问题待审核，暂不能签名。', 'hold'],
  record_wait: [3, '等待整表就绪', '本条问题已通过审核，整张检查表暂未具备验收条件。', 'hold'],
  sign: [3, '站点验收', '等待站经理签名验收，验收后由站点处理整改。'],
  rectify: [4, '站点整改', '站点提交整改结果及相关材料后，进入复核。'],
  rework: [4, '退回重改', '复核未通过。站点按退回意见重新处理，提交后再次进入复核。', 'returned'],
  appeal_return: [4, '申诉驳回', '申诉未通过，已恢复整改。站点需提交整改结果，不能再次申诉。', 'returned'],
  area: [5, '片区复核', '片区通过后由非油事业部终审；不通过则退回站点整改。'],
  field: [5, '盛大现场复核', '盛大提交现场复核意见后，无论结果如何，均由非油事业部终审。'],
  department: [5, '非油终审', '非油事业部作最终判定。若需重新整改，先退回片区，再由片区转回站点。'],
  area_return: [5, '待片区转交', '非油事业部已退回。等待片区转交站点，目前尚未进入站点整改。', 'hold'],
  quality: [5, '质安部复核', '督导中心已转交质安部。复核通过后办结，不通过则退回站点。'],
  review: [5, '问题复核', '核对站点提交的整改结果。通过后办结，不通过则退回站点。'],
  closed: [6, '已闭环', '问题已闭环，暂无待办。', 'done'],
  unable: [6, '站级无法整改', '站级无法整改申请已通过，区别于整改完成。', 'done'],
  rejected: [2, '审核否决', '问题审核未通过，已销毁，不进入整改。', 'stopped', audit],
  appeal: [4, '申诉处理中', '整改暂停，等待申诉处理结果。', 'hold', appeal],
  appeal_area: [5, '片区初审', '申诉期间暂停整改。初审通过后转质安部终审，驳回则恢复整改。', 'hold', appeal],
  appeal_quality: [6, '质安部终审', '申诉初审已通过。终审通过则销毁问题，驳回则恢复整改。', 'hold', appeal],
  appeal_won: [6, '申诉通过', '申诉已通过，问题已销毁，无需继续整改。', 'done', appeal],
  unknown: [-1, '查看流转', '当前环节暂无法确定，请查看流转记录。', 'neutral', []],
}

export function progressView(progress) {
  const stage = progress?.stage
  const [index, label, hint, tone = 'active', steps = usual] = stages[stage] || stages.unknown
  const owner = progress?.owner || ''
  const terminal = tone === 'done' || tone === 'stopped'
  const caption = stage === 'review' && owner ? owner + '复核' : label
  return { index, label, caption, hint, tone, steps, owner, terminal }
}

export function eventGroup({ action_type: action = '' }) {
  if (action.startsWith('appeal_')) return '申诉'
  if (action === 'issue_updated') return '信息修改'
  if (action === 'rectification_submitted' || action.startsWith('review_') || action.startsWith('non_oil_')) return '整改复核'
  return '登记与审核'
}

export function elapsedText(ms) {
  if (!Number.isFinite(ms) || ms < 0) return '时间未记录'
  if (ms < 1000) return '不足 1 秒'
  const seconds = Math.floor(ms / 1000)
  const days = Math.floor(seconds / 86400)
  const hours = Math.floor(seconds / 3600) % 24
  const minutes = Math.floor(seconds / 60) % 60
  if (days) return `${days}天 ${hours}小时 ${minutes}分`
  if (hours) return `${hours}小时 ${minutes}分`
  return (minutes ? minutes + '分 ' : '') + seconds % 60 + '秒'
}

export function elapsedRows(progress, now) {
  const { intervals, current_since_ms: since } = progress.timing
  const rows = [...intervals]
  if (since != null) rows.push({ stage: progress.stage, start_ms: since, end_ms: now, active: true })
  let round = 0
  return rows.map(row => {
    if (['rectify', 'rework', 'appeal_return'].includes(row.stage)) round++
    const label = {
      before_audit: '确认与审核（合计）', before_sign: '登记至验收（合计）',
      rectify_review: '整改与复核（合计）',
      incomplete: '历史时间点缺失', review: '问题复核',
      record_confirm: '等待同表确认', record_audit: '等待同表审核',
    }[row.stage] || progressView(row).label
    const repeated = ['rectify', 'rework', 'review', 'quality', 'area', 'area_return', 'field', 'department'].includes(row.stage)
    return { ...row, label, round: repeated && round ? round : null,
      duration: row.end_ms == null ? null : row.end_ms - row.start_ms }
  })
}

const transfers = {
  non_oil_area_review_passed: '片区',
  non_oil_field_review_requested: '非油事业部',
  non_oil_field_review_passed: '盛大',
  non_oil_field_review_returned: '盛大',
  non_oil_department_returned: '非油事业部',
  review_transferred_to_quality: '督导中心',
}

export function reviewTrail(progress, events) {
  const current = { area_return: '片区', department: '非油事业部', field: '盛大', quality: '质安部' }[progress.stage]
  if (!current) return []
  // Do not infer earlier handoffs when a legacy record lacks the submission event.
  const start = events.findLastIndex(e => ['rectification_submitted', 'inspection_reset', 'review_submitted',
    'non_oil_area_returned_to_station'].includes(e.action_type))
  if (events[start]?.action_type !== 'rectification_submitted') return []
  const previous = events.slice(start + 1).map(e => transfers[e.action_type]).filter(Boolean)
  return previous.length ? [...previous, current] : []
}
