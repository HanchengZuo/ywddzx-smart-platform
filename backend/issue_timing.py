"""Elapsed wall time reconstructed from actual workflow transitions (not edits)."""
from zoneinfo import ZoneInfo

SHANGHAI = ZoneInfo('Asia/Shanghai')
TERMINAL = {'closed', 'unable', 'rejected', 'appeal_won'}
TRANSITIONS = {
    'review_transferred_to_quality': 'quality',
    'review_transfer_recalled': 'review',
    'non_oil_area_review_passed': 'department',
    'non_oil_field_review_requested': 'field',
    'non_oil_field_review_passed': 'department',
    'non_oil_field_review_returned': 'department',
    'non_oil_department_returned': 'area_return',
    'non_oil_area_returned_to_station': 'rework',
    'appeal_submitted': 'appeal_area',
    'appeal_area_approved': 'appeal_quality',
    'appeal_quality_approved': 'appeal_won',
    'appeal_timeout_approved': 'appeal_won',
    'appeal_quality_rejected': 'appeal_return',
    'appeal_area_rejected': 'appeal_return',
    'appeal_timeout_rejected': 'appeal_return',
    'appeal_cancelled': 'rectify',
}
RESULTS = {'已闭环': 'closed', '已整改': 'closed', '站级无法整改': 'unable',
           '站经无法整改': 'unable', '待整改': 'rework', '已销毁': 'rejected'}


def millis(value):
    if value is None:
        return None
    # Operational columns are local timestamps; history uses timestamptz.
    if value.tzinfo is None:
        value = value.replace(tzinfo=SHANGHAI)
    return int(value.timestamp() * 1000)


def measure(issue, events, stage, non_oil=False, restricted=False):
    start = millis(issue['created_at'])
    now = millis(issue['read_at'])
    terminal = stage in TERMINAL
    marks = []
    first_review = 'area' if non_oil else 'review'

    def mark(at, target):
        if target and at is not None and start <= at <= now:
            marks.append((at, target))

    if start is None or start > now:
        return None
    mark(start, 'confirm')
    kinds = {e['action_type'] for e in events}
    personal = millis(issue.get('confirmed_at'))
    audit = millis(issue.get('audited_at'))
    completed = millis(issue.get('inspector_completed_at'))
    signed = millis(issue.get('station_manager_signed_at'))
    review = millis(issue.get('review_at'))
    submitted = millis(issue.get('rectification_at'))
    if personal is not None and (not audit or personal <= audit):
        mark(max(start, personal), 'audit')
    if 'inspection_completed' not in kinds:
        mark(completed, 'record_complete')
    if 'audit_changed' not in kinds and issue.get('audit_status') in ('approved', 'rejected'):
        mark(audit, 'rejected' if stage == 'rejected' else 'sign')
    if not kinds.intersection({'inspection_signed', 'inspection_auto_accepted'}):
        mark(signed, 'rectify')
    if 'rectification_submitted' not in kinds:
        mark(submitted, first_review)
    if 'review_submitted' not in kinds and stage in ('closed', 'unable', 'rework'):
        mark(review, stage)

    # An approved issue may wait for other inspectors and audits before signing is possible.
    # Some legacy records were backfilled as completed after the actual signature.
    if signed and completed and completed > signed:
        completed = None
    ready = max((t for t in (completed, millis(issue.get('last_table_audit_at')))
                 if t and (not signed or t <= signed)), default=None)
    if ready and audit and ready > audit:
        mark(ready, 'ready')
    for event in events:
        action = event['action_type']
        target = event.get('to_status') or ''
        at = millis(event.get('occurred_at'))
        if action == 'inspection_completed':
            mark(at, 'confirm' if '待检查人确认' in target else 'record_complete')
        elif action == 'inspection_reset':
            mark(at, 'audit' if '待审核' in target else 'confirm')
        elif action == 'audit_changed':
            mark(at, {'审核通过': 'sign', '审核否决': 'rejected', '待审核': 'audit'}.get(event.get('result') or target))
        elif action in ('inspection_signed', 'inspection_auto_accepted'):
            mark(at, 'sign' if '撤销' in target else 'rectify')
        elif action == 'rectification_submitted':
            # Legacy imports substituted the registration time for missing submission times.
            if at != start or submitted or 'issue_created' in kinds:
                mark(at, first_review)
        elif action in ('review_submitted', 'status_changed'):
            mark(at, RESULTS.get(target))
        else:
            mark(at, TRANSITIONS.get(action))

    intervals = []
    current, since = 'confirm', start
    for at, target in sorted(marks, key=lambda m: m[0]):
        if current in TERMINAL and target in ('rectify', 'record_complete', 'ready'):
            continue
        if target == 'rectify' and current not in ('sign', 'record_confirm', 'record_audit', 'record_wait',
                                                    'appeal_area', 'appeal_quality', 'confirm', 'audit'):
            continue
        if target == 'record_complete':
            if current == 'confirm':
                target = 'audit'
            elif current == 'record_confirm':
                target = 'record_audit' if (ready and ready > at) or stage == 'record_audit' else 'sign'
            else:
                continue
        elif target == 'ready':
            if current not in ('record_confirm', 'record_audit'):
                continue
            target = 'sign'
        elif target == 'sign' and at == audit:
            if completed and completed > at:
                target = 'record_confirm'
            elif ready and ready > at:
                target = 'record_audit'
            elif stage in ('record_confirm', 'record_audit', 'record_wait'):
                target = stage
        if current == target or (current == 'appeal_won' and target == 'rejected'):
            continue
        # No confirmation timestamp survives on some older audits: only the
        # combined duration can be measured, not the time spent in each queue.
        if current == 'confirm' and target in ('sign', 'record_confirm', 'record_audit', 'rejected'):
            current = 'before_audit'
        if current == 'confirm' and target == 'rectify':
            current = 'before_sign'
        if current in ('rectify', 'rework', 'appeal_return') and target in ('closed', 'unable', 'rework'):
            current = 'rectify_review'
        if at > since or current not in TERMINAL:
            intervals.append([current, since, at])
        current, since = target, at

    if restricted:
        def public(key):
            return 'record_wait' if key in ('record_confirm', 'record_audit') else key
        current = public(current)
        merged = []
        for key, begin, finish in intervals:
            key = public(key)
            if merged and key == merged[-1][0] == 'record_wait':
                merged[-1][2] = finish
            else:
                merged.append([key, begin, finish])
        if current == 'record_wait' and merged and merged[-1][0] == current:
            since = merged.pop()[1]
        intervals = merged

    # Do not run an active clock from an unrelated event or past a missing closure.
    end = since if terminal and current == stage else None
    active = since if not terminal and current == stage else None
    if not terminal and active is None and current not in TERMINAL:
        intervals.append(['incomplete', since, None])
    return dict(start_ms=start, now_ms=now, end_ms=end, current_since_ms=active,
                intervals=[dict(stage=key, start_ms=a, end_ms=b) for key, a, b in intervals])
