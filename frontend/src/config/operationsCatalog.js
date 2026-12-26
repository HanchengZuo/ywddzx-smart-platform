import { reportPerspective } from '../utils/reportAccess.js'

export const operationsPages = [
  {
    key: 'overview',
    path: '/operations/overview',
    permission: 'view_operations_overview',
    title: '运营驾驶舱',
    icon: '舱',
    description: '一屏掌握巡检采集、审核准备与问题分布，不必等待月底审核。',
  },
  {
    key: 'panorama',
    path: '/operations/panorama',
    permission: 'view_panorama',
    title: '全景画像',
    icon: '像',
    description: '按月查看巡检画像、规范归因与证据，管理分析版本。',
  },
  {
    key: 'expert',
    path: '/operations/expert',
    permission: 'view_expert_qa',
    title: '专家问答',
    icon: '问',
    description: '基于全局业务资料和数据库事实，提供带来源的专家问答。',
  },
]

export const operationsMenuPages = [
  operationsPages[0],
  operationsPages[1],
  {
    key: 'station-map',
    path: '/inspection/station-map',
    permission: 'view_station_map',
    title: '站点地图',
    icon: '图',
    description: '查看站点分布、站点状态和地图事件流。',
  },
  ...operationsPages.slice(2),
  {
    key: 'reports',
    path: '/inspection/reports',
    title: 'AI报告生成',
    icon: '报',
    description: '督导中心按权限配置和生成巡检报告，处室可查看、导出本部门成稿。',
  },
]

export function getVisibleOperationsPages(role, permissions, isPageVisible) {
  return operationsMenuPages.filter(page => {
    if (!isPageVisible(page.path)) return false
    if (page.key === 'reports') return Boolean(reportPerspective(role, permissions))
    return role === 'root' || Boolean(permissions[page.permission])
  })
}
