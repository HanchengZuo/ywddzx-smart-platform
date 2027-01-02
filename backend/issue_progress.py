"""Read-only projection of the current issue route; events are evidence, not state."""
from non_oil_review import stage_for

# Keep route-only fields private. The paginated lists do not fetch the history.
PROGRESS_COLUMNS = """
    t.checklist_mode AS progress_mode,
    i.non_oil_review_stage AS progress_stage,
    i.quality_review_handoff_id IS NOT NULL AS progress_quality,
    ins.inspector_completion_status AS progress_record_completion,
    CASE WHEN i.status='待整改' AND i.audit_status='approved'
              AND ins.sign_status IS DISTINCT FROM '已签名确认'
         THEN EXISTS (SELECT 1 FROM issues other WHERE other.inspection_id=i.inspection_id
                        AND COALESCE(other.audit_status,'pending')='pending')
    END AS progress_blocked,
    CASE WHEN i.status='申诉中' OR i.audit_status='rejected'
              OR (i.status='待整改' AND i.audit_status='approved')
         THEN (SELECT CASE WHEN a.status <> 'rejected'
                 OR a.updated_at::timestamp >= COALESCE(i.review_at,'-infinity'::timestamp) THEN a.status END
               FROM inspection_issue_appeals a WHERE a.issue_id=i.id
               ORDER BY a.id DESC LIMIT 1)
    END AS progress_appeal
"""

DEPARTMENT_NAMES = {'finance': '财务部', 'development_plan': '发展计划部', 'oil_gas': '油气事业部'}


def project(issue, status, department, record_complete):
    """Status has already applied the list's personal confirmation and signature rules."""
    appeal = issue.get('progress_appeal')
    owner = DEPARTMENT_NAMES.get(department, '督导中心')
    if status == '待确认':
        return dict(stage='confirm', owner='检查人')
    if status == '待审核':
        return dict(stage='audit', owner='督导中心')
    if status == '待签名':
        if not record_complete:
            return dict(stage='record_confirm', owner='同表检查人')
        if issue.get('progress_blocked'):
            return dict(stage='record_audit', owner='督导中心')
        return dict(stage='sign', owner='站点')
    if status == '待整改':
        if issue.get('appeal_rejected') or appeal == 'rejected':
            return dict(stage='appeal_return', owner='站点')
        if issue.get('review_result') in ('整改不通过', '整改未通过', '驳回站级无法整改'):
            return dict(stage='rework', owner='站点')
        return dict(stage='rectify', owner='站点')
    if status == '申诉中':
        stage, handler = {'area_pending': ('appeal_area', '所属片区'),
                          'quality_pending': ('appeal_quality', '质安部')}.get(appeal, ('appeal', ''))
        return dict(stage=stage, owner=handler)
    if status == '待复核':
        if department == 'non_oil':
            stage = stage_for(dict(non_oil_review_stage=issue.get('progress_stage') or issue.get('non_oil_review_stage')))
            return dict(stage=stage, owner={'area': '所属片区', 'department': '非油事业部',
                                            'field': '盛大（督导中心）', 'area_return': '所属片区'}.get(stage, ''))
        if issue.get('progress_quality') or issue.get('quality_review_handoff_id'):
            return dict(stage='quality', owner='质安部')
        return dict(stage='review', owner=owner)
    if status == '已销毁':
        return dict(stage='appeal_won' if appeal == 'approved' else 'rejected', owner='')
    return dict(stage={'已闭环': 'closed', '站级无法整改': 'unable'}.get(status, 'unknown'), owner='')


def enrich_detail(cur, issue, progress, events, appeal_allowed):
    """Only show deadlines for the active step, using the workflow's own enabled policies."""
    progress['rounds'] = sum(e['action_type'] == 'rectification_submitted' for e in events)
    progress['auto_audit'] = issue.get('audit_source') == 'automatic' and issue['audit_status'] != 'pending'
    stage = progress['stage']
    progress['auto_sign'] = (stage != 'rejected' and issue.get('quality_accept_source') == 'automatic'
                             and issue['inspection_sign_status'] == '已签名确认')
    if stage == 'sign':
        deadline = """CASE WHEN is_quality_deadline_table(i.inspection_table_id) THEN
            quality_effective_deadline('acceptance',ins.quality_accept_deadline_at,ins.quality_accept_started_at) END"""
    elif stage in ('rectify', 'rework') and appeal_allowed:
        deadline = """CASE WHEN NOT EXISTS (SELECT 1 FROM inspection_issue_appeal_claims WHERE issue_id=i.id)
            THEN quality_effective_deadline('appeal',i.quality_appeal_deadline_at,i.quality_appeal_started_at) END"""
    elif stage in ('appeal_area', 'appeal_quality'):
        phase = 'area_review' if stage == 'appeal_area' else 'quality_review'
        deadline = f"""(SELECT quality_effective_deadline('{phase}',a.review_deadline_at,
            CASE WHEN a.review_phase='{phase}' THEN a.review_started_at END)
            FROM inspection_issue_appeals a WHERE a.issue_id=i.id
            AND a.status IN ('area_pending','quality_pending') ORDER BY a.id DESC LIMIT 1)"""
    else:
        return
    cur.execute(f"""SELECT EXTRACT(EPOCH FROM {deadline}) * 1000 AS deadline_ms,
        EXTRACT(EPOCH FROM CURRENT_TIMESTAMP) * 1000 AS server_now_ms
        FROM issues i JOIN inspections ins ON ins.id=i.inspection_id WHERE i.id=%s""", (issue['id'],))
    clock = cur.fetchone()
    if clock and clock['deadline_ms']:
        progress.update({name: int(value) for name, value in clock.items()})
