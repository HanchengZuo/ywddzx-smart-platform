import { createRouter, createWebHistory } from 'vue-router'
import { notificationTarget } from '../utils/notificationTarget'
import InspectionStandardsView from '../views/inspection/InspectionStandardsView.vue'
import StationMapView from '../views/inspection/StationMapView.vue'
import { operationsPages } from '../config/operationsCatalog'
import { certificatePages, canAccessCertificates } from '../config/certificateCatalog'
import { isSupervisorRole } from '../utils/roles'
import { canAccessIssueQueue, issueQueuePaths, legacyIssueQueuePath } from '../utils/issueQueueAccess.js'
import { reportPerspective } from '../utils/reportAccess'
import { clearAuthSession, isUsableAuthToken, verifyAuthSession } from '../utils/authSession'
import { fetchPageVisibility, isPageVisibleInSnapshot } from '../utils/pageVisibility'

const EmptyRouteView = { template: '<div></div>' }

const routes = [
  ...operationsPages.map(page => ({ path: page.path, component: page.key === 'panorama'
    ? () => import('../views/PanoramaView.vue') : page.key === 'expert'
    ? () => import('../views/operations/ExpertQaView.vue')
    : () => import('../views/operations/OperationsDashboardView.vue') })),
  { path: '/operations/rectification', redirect: '/operations/overview' },
  { path: '/operations/insights', redirect: '/operations/overview' },
  {
    path: '/',
    redirect: '/workbench'
  },
  { path: '/workbench', component: () => import('../views/WorkbenchView.vue') },
  { path: '/management/workbench', component: () => import('../views/management/WorkbenchManagementView.vue') },
  {
    path: '/login',
    component: EmptyRouteView,
    meta: { public: true }
  },
  {
    path: '/inspection/issues',
    component: () => import('../views/inspection/IssuesView.vue')
  },
  {
    path: '/inspection/register',
    component: () => import('../views/inspection/RegisterView.vue'),
  },
  {
    path: '/inspection/highlights',
    component: () => import('../views/inspection/HighlightsView.vue'),
  },
  {
    path: '/inspection/store-panoramas',
    component: () => import('../views/inspection/StorePanoramasView.vue'),
  },
  {
    path: '/inspection/standards',
    component: InspectionStandardsView
  },
  {
    path: '/inspection/checklist-originals',
    component: () => import('../views/inspection/ChecklistOriginalsView.vue')
  },
  {
    path: '/inspection/station-map',
    component: StationMapView
  },
  {
    path: '/inspection/scheduling-map',
    component: () => import('../views/inspection/SchedulingMapView.vue')
  },
  {
    path: '/inspection/staff-availability',
    component: () => import('../views/inspection/StaffAvailabilityView.vue')
  },
  {
    path: '/inspection/records',
    component: () => import('../views/inspection/RecordsView.vue')
  },
  {
    path: '/inspection/plan',
    component: () => import('../views/inspection/InspectionScheduleView.vue')
  },
  {
    path: '/inspection/task-overview',
    component: () => import('../views/inspection/ScheduleTaskOverviewView.vue')
  },
  {
    path: '/inspection/reports',
    component: () => import('../views/inspection/ReportGeneratorView.vue')
  },
  {
    path: '/inspection/my-rectifications',
    component: () => import('../views/inspection/MyRectificationIssuesView.vue')
  },
  {
    path: '/inspection/my-reviews',
    component: () => import('../views/inspection/MyReviewIssuesView.vue')
  },
  {
    path: '/inspection/my-issues',
    redirect: () => legacyIssueQueuePath(localStorage.getItem('user_role') || '')
  },
  {
    path: '/assessment',
    component: () => import('../views/Assessment.vue')
  },
  {
    path: '/assessment/attendance',
    component: () => import('../views/assessment/AttendanceView.vue')
  },
  {
    path: '/assessment/station-score',
    component: () => import('../views/assessment/StationScoreView.vue')
  },
  {
    path: '/vehicle',
    component: () => import('../views/VehicleManagement.vue')
  },
  {
    path: '/management/users',
    component: () => import('../views/management/UserDataManagementView.vue')
  },
  {
    path: '/management/stations',
    component: () => import('../views/management/StationDataManagementView.vue')
  },
  {
    path: '/management/checklists',
    component: () => import('../views/management/ChecklistDataManagementView.vue')
  },
  {
    path: '/management/internal-standards',
    component: () => import('../views/management/InternalStandardsManagementView.vue')
  },
  {
    path: '/management/inspection-completion',
    component: () => import('../views/management/InspectionCompletionManagementView.vue')
  },
  {
    path: '/management/inspection-schedule',
    component: () => import('../views/management/InspectionScheduleManagementView.vue')
  },
  {
    path: '/management/quality-deadlines',
    component: () => import('../views/management/QualityDeadlineManagementView.vue')
  },
  {
    path: '/management/auto-audit',
    component: () => import('../views/management/AutoAuditManagementView.vue')
  },
  {
    path: '/management/driving-matrix',
    component: () => import('../views/inspection/DrivingDataView.vue')
  },
  {
    path: '/management/ai-models',
    component: () => import('../views/management/AiModelManagementView.vue')
  },
  {
    path: '/notifications',
    component: () => import('../views/NotificationsView.vue')
  },
  {
    path: '/management/notifications',
    component: () => import('../views/management/NotificationManagementView.vue')
  },
  {
    path: '/management/ai-usage',
    component: () => import('../views/management/AiUsageManagementView.vue')
  },
  {
    path: '/management/page-visibility',
    component: () => import('../views/management/PageVisibilityManagementView.vue')
  },
  {
    path: '/management/security',
    component: () => import('../views/management/SecurityManagementView.vue')
  },
  {
    path: '/management/backups',
    component: () => import('../views/management/BackupManagementView.vue')
  },
  {
    path: '/inspection/certificates',
    redirect: '/certificates/ledger'
  },
  ...certificatePages.map(page => ({ path: page.path, component: () => import('../views/certificates/CertificatesView.vue'), props: { mode: page.path.split('/').pop() } })),
  {
    path: '/inspection/appeals',
    component: () => import('../views/inspection/AppealsView.vue')
  },
  {
    path: '/system-manual',
    redirect: to => ({ path: '/help-documents', query: to.query })
  },
  {
    path: '/help-documents',
    component: () => import('../views/HelpDocumentsView.vue')
  },
  {
    path: '/feedback',
    component: () => import('../views/Feedback.vue')
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

const hasPermission = (role, permissions, key) => role === 'root' || Boolean(permissions[key])

const canAccessPath = (path, role, permissions) => {
  if (path === '/help-documents') return true
  if (path === '/inspection/appeals') return true
  if (path === '/notifications') return true
  if (role === 'root') return true
  if (path === '/management/page-visibility') return hasPermission(role, permissions, 'manage_page_visibility')
  if (path === '/management/stations') return hasPermission(role, permissions, 'manage_stations')
  if (path === '/management/workbench') return hasPermission(role, permissions, 'manage_workbench')
  if (path === '/management/checklists') return hasPermission(role, permissions, 'manage_checklists')
  if (path === '/management/internal-standards') return hasPermission(role, permissions, 'manage_internal_standards')
  if (path === '/management/auto-audit') return hasPermission(role, permissions, 'manage_auto_audit_rules')
  if (path === '/management/ai-usage') return hasPermission(role, permissions, 'manage_ai_usage')
  if (path === '/management/ai-models') return hasPermission(role, permissions, 'manage_ai_models')
  if (path === '/management/notifications') return hasPermission(role, permissions, 'manage_web_push')
  if (path === '/management/inspection-schedule') return hasPermission(role, permissions, 'manage_inspection_schedule_lock_policy') ||
    hasPermission(role, permissions, 'manage_inspection_schedule_pending_policy') ||
    hasPermission(role, permissions, 'manage_inspection_schedule_calendar')
  if (path === '/management/driving-matrix') return hasPermission(role, permissions, 'view_driving_matrix')
  if (path === '/management/security') return hasPermission(role, permissions, 'manage_security')
  if (path === '/management/inspection-completion') return role === 'root'
  if (path.startsWith('/management')) return false
  if (path === '/inspection/station-map') return hasPermission(role, permissions, 'view_station_map')
  if (path === '/inspection/scheduling-map') return hasPermission(role, permissions, 'view_scheduling_map')
  if (path === '/inspection/staff-availability') return hasPermission(role, permissions, 'view_staff_availability')
  const operationsPage = operationsPages.find(page => page.path === path)
  if (operationsPage) return hasPermission(role, permissions, operationsPage.permission)
  if (path === '/inspection/register') return hasPermission(role, permissions, 'submit_inspections')
  if (path === '/inspection/standards') return hasPermission(role, permissions, 'view_inspection_standards')
  if (path === '/inspection/checklist-originals') return hasPermission(role, permissions, 'view_checklist_originals')
  if (path === '/inspection/store-panoramas') return hasPermission(role, permissions, 'view_store_panoramas')
  if (path === '/inspection/issues' || path === '/inspection/highlights') {
    return Boolean(
      permissions.view_all_inspection_issues ||
      permissions.limit_issue_station_region_scope ||
      permissions.view_own_inspection_issues ||
      permissions.submit_inspections
    )
  }
  if (path === '/inspection/records') {
    return Boolean(
      permissions.view_all_inspection_records ||
      permissions.limit_record_station_region_scope ||
      permissions.view_own_inspection_records
    )
  }
  if (path === '/inspection/plan') return hasPermission(role, permissions, 'view_inspection_schedule')
  if (path === '/inspection/task-overview') return hasPermission(role, permissions, 'view_schedule_task_overview')
  if (path === '/inspection/reports') return Boolean(reportPerspective(role, permissions))
  if (path.startsWith('/certificates/')) return canAccessCertificates(role, permissions, path)
  if (path === issueQueuePaths.rectification) return canAccessIssueQueue(role, permissions, 'rectification')
  if (path === issueQueuePaths.review) return canAccessIssueQueue(role, permissions, 'review')
  if (path === '/assessment') return hasPermission(role, permissions, 'view_assessment')
  if (path === '/assessment/attendance') return hasPermission(role, permissions, 'view_attendance')
  if (path === '/assessment/station-score') return hasPermission(role, permissions, 'view_station_scores')
  if (path === '/vehicle') return isSupervisorRole(role)
  return true
}

const resolveFallbackPath = (role, permissions, isPathVisible = () => true) => {
  const candidates = ['/workbench']
  if (role === 'root') {
    candidates.push(
      '/inspection/station-map',
      '/inspection/scheduling-map',
      '/inspection/issues',
      '/inspection/records',
      '/management/page-visibility'
    )
  }
  if (canAccessIssueQueue(role, permissions, 'rectification')) candidates.push(issueQueuePaths.rectification)
  operationsPages.forEach(page => { if (permissions[page.permission]) candidates.push(page.path) })
  if (permissions.view_station_map) candidates.push('/inspection/station-map')
  if (permissions.view_scheduling_map) candidates.push('/inspection/scheduling-map')
  if (permissions.view_staff_availability) candidates.push('/inspection/staff-availability')
  if (permissions.submit_inspections) candidates.push('/inspection/register')
  if (permissions.view_inspection_standards) candidates.push('/inspection/standards')
  if (permissions.view_checklist_originals) candidates.push('/inspection/checklist-originals')
  if (permissions.view_all_inspection_issues || permissions.limit_issue_station_region_scope || permissions.view_own_inspection_issues) {
    candidates.push('/inspection/issues')
  }
  if (permissions.view_store_panoramas) candidates.push('/inspection/store-panoramas')
  if (permissions.view_all_inspection_records || permissions.limit_record_station_region_scope || permissions.view_own_inspection_records) {
    candidates.push('/inspection/records')
  }
  if (permissions.view_inspection_schedule) candidates.push('/inspection/plan')
  if (permissions.view_schedule_task_overview) candidates.push('/inspection/task-overview')
  if (reportPerspective(role, permissions)) candidates.push('/inspection/reports')
  candidates.push(...certificatePages.filter(page => canAccessCertificates(role, permissions, page.path)).map(page => page.path))
  if (permissions.view_attendance) candidates.push('/assessment/attendance')
  if (permissions.view_station_scores) candidates.push('/assessment/station-score')
  if (permissions.view_assessment) candidates.push('/assessment')
  if (permissions.manage_stations) candidates.push('/management/stations')
  if (permissions.manage_checklists) candidates.push('/management/checklists')
  if (permissions.manage_internal_standards) candidates.push('/management/internal-standards')
  if (permissions.manage_auto_audit_rules) candidates.push('/management/auto-audit')
  if (permissions.manage_ai_models) candidates.push('/management/ai-models')
  if (permissions.view_driving_matrix) candidates.push('/management/driving-matrix')
  if (permissions.manage_ai_usage) candidates.push('/management/ai-usage')
  if (permissions.manage_security) candidates.push('/management/security')
  if (permissions.manage_page_visibility) candidates.push('/management/page-visibility')
  if (role === 'root') {
    candidates.push('/management/inspection-completion', '/management/backups', '/management/page-visibility')
  }
  if (canAccessIssueQueue(role, permissions, 'review')) candidates.push(issueQueuePaths.review)
  candidates.push('/feedback', '/help-documents')

  return candidates.find((path) => canAccessPath(path, role, permissions) && isPathVisible(path)) || '/feedback'
}

const verifyStoredAuthToken = async () => {
  const token = localStorage.getItem('auth_token')
  if (!isUsableAuthToken(token)) {
    clearAuthSession(token ? '登录已过期，请重新登录。' : '')
    return false
  }

  const result = await verifyAuthSession()
  return Boolean(result.ok)
}

const parseStoredPermissions = () => {
  try {
    return JSON.parse(localStorage.getItem('permissions') || '{}')
  } catch {
    return {}
  }
}

router.beforeEach(async (to, from, next) => {
  const token = localStorage.getItem('auth_token')

  if (to.meta.public) {
    if (to.path === '/login' && token && (await verifyStoredAuthToken())) {
      const target = notificationTarget(to.query.message)
      if (target) { next(target); return }
      const verifiedRole = localStorage.getItem('user_role')
      const verifiedPermissions = parseStoredPermissions()
      const visibilitySettings = await fetchPageVisibility()
      next(resolveFallbackPath(
        verifiedRole,
        verifiedPermissions,
        (path) => isPageVisibleInSnapshot(path, visibilitySettings)
      ))
      return
    }
    next()
    return
  }

  if (!token || !(await verifyStoredAuthToken())) {
    const target = to.path === '/notifications' && notificationTarget(to.query.message)
    next(target ? { path: '/login', query: target.query } : '/login')
    return
  }

  const verifiedRole = localStorage.getItem('user_role')
  const verifiedPermissions = parseStoredPermissions()

  if (!canAccessPath(to.path, verifiedRole, verifiedPermissions)) {
    const visibilitySettings = await fetchPageVisibility()
    next(resolveFallbackPath(
      verifiedRole,
      verifiedPermissions,
      (path) => isPageVisibleInSnapshot(path, visibilitySettings)
    ))
    return
  }

  const visibilitySettings = await fetchPageVisibility()
  const isPathVisible = (path) => isPageVisibleInSnapshot(path, visibilitySettings)
  if (!isPathVisible(to.path)) {
    const fallbackPath = resolveFallbackPath(verifiedRole, verifiedPermissions, isPathVisible)
    if (fallbackPath === to.path) {
      next()
      return
    }
    next(fallbackPath)
    return
  }

  next()
})

export default router
