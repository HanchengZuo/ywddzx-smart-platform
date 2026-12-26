export function shanghaiToday(now = new Date()) {
  const parts = new Intl.DateTimeFormat('en', {
    timeZone: 'Asia/Shanghai',
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).formatToParts(now)
  return ['year', 'month', 'day']
    .map((key) => parts.find((part) => part.type === key).value)
    .join('-')
}
export function offsetDay(day, offset) {
  const value = new Date(day + 'T12:00:00Z')
  value.setUTCDate(value.getUTCDate() + offset)
  return value.toISOString().slice(0, 10)
}
export function cellKey(row, column) {
  return `${row.station_id}:${column.key}`
}
export function isCurrentPerson(person, userId) {
  return Number(userId) > 0 && Number(person?.id) === Number(userId)
}
export function scheduleSelfRole(cell, userId) {
  const planned = cell?.assignees?.some((p) => isCurrentPerson(p, userId))
  const actual = cell?.completed_inspectors?.some((p) => isCurrentPerson(p, userId))
  return planned && actual ? '我的计划及实绩' : actual ? '我的实绩' : planned ? '我的计划' : ''
}
export function personCanSchedule(person, mode) {
  return (
    person.id &&
    person.available === true &&
    !(person.planned_modes || []).some((value) => value !== mode) &&
    !(person.actual_modes || []).some((value) => value.mode !== mode)
  )
}
export function availabilityLabel(person, mode) {
  if (!person.id) return '账号未匹配'
  if (person.available === false) return person.reason || '没空'
  if (person.available == null) return '暂不可排'
  if (!personCanSchedule(person, mode)) return '已安排另一种检查'
  return '有空'
}
export function canQuickToggleAvailability(cell, day, today, canEdit) {
  return Boolean(
    canEdit && cell && day >= today && !cell.read_only && !cell.has_actual &&
    !(cell.actual_modes || []).length && !(cell.planned_modes || []).length &&
    !cell.daily_assignment && !cell.dispatch?.total && !cell.dispatch?.has_dispatch,
  )
}
export function staffCellPresentation(cell, day, today) {
  const actual = cell.actual_modes || []
  const actualDetail = actual
    .map((item) => `${item.mode === 'offline' ? '现场' : '视频'} ${item.count} 张检查表`)
    .join(' · ')
  if (cell.available === false || (day < today && cell.history_status === 'busy'))
    return {
      tone: 'busy',
      stage: day < today ? '原始档期' : '不派工',
      label: '没空',
      detail: (cell.reason || '未填写原因') + (actualDetail ? ` · 实绩：${actualDetail}` : ''),
    }
  const work = cell.dispatch || {}
  const historicalPlan = day < today && work.day_end_plan
  if (work.total || historicalPlan) {
    const plan = historicalPlan || work
    const modes = actual.length ? actual.map((item) => item.mode) : plan.modes
    const tone = modes.length > 1 ? 'mixed' : modes[0]
    const hasActual = actual.length || work.completed
    const progress = historicalPlan
      ? `原派工 ${plan.station_total} 站 · ${plan.total} 项`
      : `已完成 ${work.completed}/${work.total} 项 · ${work.station_completed}/${work.station_total} 站`
    return {
      tone,
      stage: hasActual ? '实绩' : '已派工',
      label: tone === 'mixed' ? '现场 / 视频' : tone === 'offline' ? '现场巡检' : '视频巡检',
      detail: [actualDetail, progress, day < today && !hasActual && '无实绩'].filter(Boolean).join(' · '),
    }
  }
  if (day < today && cell.history_status && !actual.length) {
    const tone = cell.history_status === 'busy' ? 'busy' : cell.history_status
    return {
      tone,
      stage: '人工补录',
      label: tone === 'busy' ? '没空' : tone === 'offline' ? '现场巡检' : '视频巡检',
      detail: tone === 'busy' ? cell.reason || '未填写原因' : '人工记录 · 保留原始巡检数据',
    }
  }
  if (day < today && !actual.length) {
    return { tone: 'past', stage: '历史', label: '无记录',
      detail: work.cancelled ? '原派工已撤销' : cell.daily_assignment ? '仅分组，未派工' : '' }
  }
  const modes = [
    ...new Set(actual.length ? actual.map((item) => item.mode) : cell.planned_modes || []),
  ]
  if (modes.length) {
    const tone = modes.length > 1 ? 'mixed' : modes[0]
    const name = tone === 'mixed' ? '现场 / 视频' : tone === 'offline' ? '现场巡检' : '视频巡检'
    return {
      tone,
      stage: actual.length ? '实绩' : '已排班',
      label: name,
      detail: actual.length
        ? actualDetail
        : cell.daily_assignment?.group_name || '已安排 · 等待巡检记录',
    }
  }
  return { tone: 'free', stage: '可排班', label: '有空',
    detail: cell.is_default ? '系统默认有空 · 可安排' : '可选择此人派工' }
}
export function staffTodaySummary(board) {
  const result = { free: 0, busy: 0, mixed: 0, offline: 0, online: 0 }
  if (!board) return result
  if (board.today_summary) return { ...result, ...board.today_summary }
  for (const person of board.people) {
    const cell = person.cells[board.today]
    if (!cell) continue
    const state = staffCellPresentation(cell, board.today, board.today)
    result[state.tone]++
  }
  return result
}
export function taskGroups(tasks) {
  const groups = new Map()
  for (const task of tasks) {
    const key = `${task.scheduled_date}:${task.mode}:${task.station_id}`
    if (!groups.has(key)) groups.set(key, { key, ...task, tasks: [] })
    groups.get(key).tasks.push(task)
  }
  return [...groups.values()]
}
