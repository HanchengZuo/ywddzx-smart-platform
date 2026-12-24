import { PAGE_VISIBILITY_GROUPS } from '../config/pageVisibilityCatalog.js'

// These two sidebar entries intentionally have no global page-visibility switch.
const menu = PAGE_VISIBILITY_GROUPS.flatMap(section => {
  const pages = [...section.pages]
  if (section.key === 'common') pages.unshift({ path: '/notifications', title: '通知中心' })
  if (section.key === 'management') pages.push({ path: '/management/page-visibility', title: '页面显示管理' })
  return pages.map(({ path, title }) => ({ path, title, section: section.title }))
})

const categoryAliases = {
  '亮点列表': '巡检问题列表',
  '证照登记': '证照管理', '证照台账': '证照管理', '证照提醒': '证照管理',
}
const rootOnly = ['用户数据管理', '巡检封存管理', '质安流程时限管理', '数据备份管理']
const fixedRules = {
  '车辆管理系统': '仅 root、督导组管理人员和督导组组员可访问，由账号角色决定。',
  '通知中心': '所有登录用户均可访问。通知订阅由用户在自己的设备上管理。',
  '系统反馈': '所有登录用户均可提交反馈、查看反馈广场和参与讨论。',
}
const menuNotes = {
  '巡检规范库数据管理': '维护规范与切换全平台登记来源分开授权。仅授予管理权限时，可增改规范和导入导出，但不能切换来源。',
  '巡检问题列表': '与亮点列表共用数据范围和操作权限。修改后两处同步生效。',
  '亮点列表': '与巡检问题列表共用数据范围和操作权限。修改后两处同步生效。',
  '证照登记': '此处只设置登记范围。证照台账和提醒的查看范围单独设置。',
  '证照台账': '与证照提醒共用查看范围，不包含登记权限。',
  '证照提醒': '与证照台账共用查看范围，不包含登记权限。',
  '帮助文档': '所有登录用户均可阅读，以下权限只控制编辑。',
  '申诉空间': '页面对所有登录用户开放。片区经理和安全专员按片区初审，终审仅限获授权的质安部账号。',
}

// Page paths identify navigation entries; the original categories and permission keys
// still drive scope editors, dependencies and the saved authorization payload.
export function permissionMenuGroups(groups) {
  const catalog = new Map(groups.map(group => [group.category, group.items]))
  const used = new Set()
  const pages = menu.map(page => {
    const { title } = page
    const category = categoryAliases[title] || title
    let items = catalog.get(category) || []
    if (category === '证照管理') {
      const key = title === '证照登记' ? 'register_all_certificates' : 'view_all_certificates'
      items = items.filter(item => item.key === key)
    }
    if (title === '巡检问题列表' || title === '巡检记录') {
      items = [...items, ...(catalog.get('巡检信息显示') || [])]
    }
    items.forEach(item => used.add(item.key))
    const fixed = rootOnly.includes(title) ? '仅 root 系统管理员可访问，不支持单独授权。' : fixedRules[title]
    const note = items.length ? menuNotes[title] : fixed || '当前角色没有可单独配置的权限项。'
    return { ...page, category, items, note }
  })
  // Never discard new backend permissions that are not yet mapped to a menu.
  for (const group of groups) {
    const items = group.items.filter(item => !used.has(item.key))
    if (items.length) pages.push({ ...group, title: group.category, section: '其他权限', path: 'extra:' + group.category, items })
  }
  return pages
}

export function distinctPermissionItems(groups) {
  return [...new Map(groups.flatMap(group => group.items.map(item => [item.key, item]))).values()]
}

const matches = (values, query) => values.some(value => String(value || '').toLocaleLowerCase().includes(query))

export function filterPermissionGroups(groups, keyword, status) {
  const query = String(keyword || '').trim().toLocaleLowerCase()
  if (!query && (!status || status === 'all')) return groups
  return groups.flatMap(group => {
    const pageMatches = !query || matches([group.section, group.title, group.category], query)
    const items = group.items.filter(item => (
      (!status || status === 'all' || item.enabled === (status === 'enabled')) &&
      (pageMatches || matches([item.category, item.name, item.description, item.key, item.source, ...(item.scope?.values || [])], query))
    ))
    if (!items.length && !(pageMatches && !group.items.length && (!status || status === 'all'))) return []
    // Editors keep related switches together; the read-only inspector filters individual items.
    return [status ? { ...group, items } : group]
  })
}

export function countEnabledPermissions(group, permissions, role) {
  if (role === 'root') return group.items.length
  return group.items.filter((item) => Boolean(permissions[item.key])).length
}

export function resolvePermissionCategory(groups, current, keyword = '') {
  const exact = groups.find(group => group.title === keyword.trim())
  if (exact) return exact.path
  return groups.some(group => (group.path || group.category) === current)
    ? current : (groups[0]?.path || groups[0]?.category || '')
}
const categoryOrder = menu.map(page => categoryAliases[page.title] || page.title)

export function sortPermissionGroups(groups) {
  const rank = (category) => {
    if (category === '巡检信息显示') return categoryOrder.indexOf('巡检问题列表') + 0.5
    const index = categoryOrder.indexOf(category)
    return index < 0 ? categoryOrder.length : index
  }
  return [...groups].sort((a, b) => rank(a.category) - rank(b.category))
}
