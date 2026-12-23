// Station detail rows are already audited; pre-audit counts are aggregate-only.
export const registrationTotal = (summary) => summary?.pending_confirmation == null
  ? summary?.total || 0
  : summary.total + summary.pending_confirmation + summary.pending_audit

export const auditProgress = (summary) =>
  registrationTotal(summary) ? (summary.reviewed / registrationTotal(summary)) * 100 : 0

export function monthlyTrend(days, through) {
  if (!days.length) return []
  const counts = new Map()
  for (const row of days) {
    const month = row.day.slice(0, 7)
    counts.set(month, (counts.get(month) || 0) + row.registered)
  }
  const rows = []
  const cursor = new Date(days[0].day.slice(0, 7) + '-01T00:00:00Z')
  const end = new Date(through + 'T00:00:00Z')
  while (cursor <= end) {
    const day = cursor.toISOString().slice(0, 7)
    rows.push({ day, registered: counts.get(day) || 0 })
    cursor.setUTCMonth(cursor.getUTCMonth() + 1)
  }
  return rows
}

export function intakeSignals(data) {
  const total = data?.summary?.total || 0
  const activeDays = data?.summary?.active_days || 0
  const peak = [...(data?.trend || [])]
    .filter((row) => row.registered > 0)
    .sort((a, b) => b.registered - a.registered || a.day.localeCompare(b.day))[0]
  const modes = data?.modes || []
  const modeTotal = modes.reduce((sum, row) => sum + row.count, 0)
  let offset = 0
  return {
    peak: peak || null,
    activeDayAverage: activeDays ? (total / activeDays).toFixed(1) : '—',
    modeTotal,
    modes: modes.map((row, index) => {
      const share = modeTotal ? (row.count / modeTotal) * 100 : 0
      const result = {
        ...row,
        share,
        offset,
        color: ['#52dded', '#739df5', '#6ee2bb', '#e8bc77'][index % 4],
      }
      offset += share
      return result
    }),
  }
}

export function intakeMetrics(data) {
  if (!data) return []
  const s = data.summary,
    r = data.records,
    h = data.highlight_summary
  if (data.station_view) return [
    { label: '现场巡检触达站次', value: r.onsite_visits, unit: '站次', hint: '同月现场巡检合并为 1 站次，含空表', tone: 'cyan' },
    { label: '已登记问题', value: registrationTotal(s), unit: '项', hint: '含待确认、待审核及已审核登记', tone: 'cyan' },
    { label: '待确认', value: s.pending_confirmation, unit: '项', hint: '检查人尚未确认完成', tone: 'amber' },
    { label: '待审核登记', value: s.pending_audit, unit: '项', hint: '检查人已确认，等待审核', tone: 'amber' },
    { label: '活跃登记日', value: s.active_days, unit: '天', hint: '已审核登记涉及的自然日', tone: 'mint' },
    { label: '亮点登记', value: h.count, unit: '项', hint: `已确认 ${h.approved} · 已否决 ${h.rejected}`, tone: 'mint' },
  ]
  return [
    {
      label: '巡检触达站点',
      value: r ? r.stations : '—',
      unit: '座',
      hint: r ? `底层巡检记录 ${r.records} 条 · 含零问题巡检` : '无巡检记录查看权限',
      tone: 'cyan',
    },
    {
      label: '已登记问题',
      value: s.total,
      unit: '项',
      hint: `包含待审核 · 已否决/销毁 ${s.destroyed} 项`,
      tone: 'cyan',
    },
    {
      label: '待审核登记',
      value: s.pending_audit,
      unit: '项',
      hint: '待集中审核的发现线索 · 非确认问题',
      tone: 'amber',
    },
    {
      label: '有问题站点',
      value: s.discovery_stations,
      unit: '座',
      hint: `${s.live} 项在库问题 · 含可见待审核登记`,
      tone: 'cyan',
    },
    {
      label: '活跃登记日',
      value: s.active_days,
      unit: '天',
      hint: '所选窗口内有问题登记的自然日',
      tone: 'mint',
    },
    {
      label: '亮点登记',
      value: h.count,
      unit: '项',
      hint: `待审 ${h.pending} · 已确认 ${h.approved} · 已否决 ${h.rejected}`,
      tone: 'mint',
    },
  ]
}
