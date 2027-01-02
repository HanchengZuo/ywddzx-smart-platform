"""Station appeal transactions. All identity and scope come from the authenticated session."""
from types import SimpleNamespace
from datetime import date, datetime, time, timedelta
from flask import g, jsonify, request
from quality_deadlines import initialize_appeal_review, capture_quality_handoff, responsible_users
from web_push_business import notify_appeal
from area_roles import AREA_ROLES, PUBLISHED_ISSUE_SQL, is_area_appeal_reviewer, is_area_specialist

ACTIVE = ('area_pending', 'quality_pending')
APPEAL_LABELS = {
    'appeal_submitted': '站点发起申诉',
    'appeal_area_approved': '片区通过申诉，转质安部终审',
    'appeal_area_rejected': '片区驳回申诉，恢复整改',
    'appeal_quality_approved': '质安部通过申诉，问题已销毁',
    'appeal_quality_rejected': '质安部驳回申诉，恢复整改',
    'appeal_cancelled': '申诉取消',
    'appeal_timeout_approved': '系统超时通过申诉，问题已销毁',
    'appeal_timeout_rejected': '系统超时拒绝申诉，恢复整改',
}


def appeal_table_allowed(core, name, mode):
    return (core.normalize_checklist_scope_name(name), core.normalize_checklist_mode(mode)) in core.QUALITY_SAFETY_DEFAULT_CHECKLIST_SCOPE


def area_regions(core, cur, user):
    # Force regional scoping even when unrelated issue-view permissions are unrestricted.
    return core.get_effective_station_region_scope_values(
        cur, user, 'limit_issue_station_region_scope', {'limit_issue_station_region_scope': True}
    ) or set()


def can_review_area(core, cur, user, region, inspection_table_id=None):
    role = user.get('role')
    return (
        is_area_appeal_reviewer(role)
        and core.normalize_station_region_value(region) in area_regions(core, cur, user)
        and (role == 'area_account' or (
            inspection_table_id is not None and core.is_inspection_table_allowed_for_user(
                cur, user, inspection_table_id, 'limit_issue_inspection_table_scope')
        ))
    )


def can_decide(core, cur, user, appeal):
    if appeal['status'] == 'area_pending':
        return can_review_area(core, cur, user, appeal['region'], appeal.get('inspection_table_id'))
    return (appeal['status'] == 'quality_pending' and user.get('role') == 'quality_safety'
            and core.has_permission(cur, user, 'review_quality_appeals'))


def appeal_scope(core, cur, user):
    # A successful appeal destroys the issue but must preserve its own decision in the archive.
    visible = f"(({PUBLISHED_ISSUE_SQL}) OR (a.status='approved' AND i.status='已销毁'))"
    if user.get('role') == 'station_manager':
        return ['i.station_id = %s', visible], [user.get('station_id')]
    if user.get('role') in AREA_ROLES:
        where, params = ["COALESCE(NULLIF(TRIM(s.region), ''), '未填写片区') = ANY(%s)"], [list(area_regions(core, cur, user))]
        if is_area_specialist(user.get('role')) and not core.append_inspection_table_scope_filter(
                cur, user, where, params, 'i.inspection_table_id', 'limit_issue_inspection_table_scope'):
            where.append('FALSE')
        return [*where, visible], params
    if core.is_root_user(user) or user.get('role') == 'quality_safety':
        return [], []
    return core.build_issue_list_visibility_scope(cur, user)


APPEAL_JOINS = '''FROM inspection_issue_appeals a JOIN issues i ON i.id=a.issue_id
  JOIN stations s ON s.id=i.station_id JOIN inspections ins ON ins.id=i.inspection_id
  JOIN inspection_tables t ON t.id=i.inspection_table_id'''


def append_list_filters(where, params, args, user, timezone, archive):
    """Append parameterized filters after the caller's unchanged visibility scope."""
    region = args.get('region', '').strip()[:200]
    if region:
        where.append("COALESCE(NULLIF(TRIM(s.region), ''), '未填写片区') = %s")
        params.append(region)
    table_id = args.get('table_id', '')
    if table_id:
        if not table_id.isascii() or not table_id.isdigit() or not 0 < int(table_id) <= 2147483647:
            raise ValueError('请选择有效的检查表。')
        where.append('i.inspection_table_id = %s')
        params.append(int(table_id))
    dates = {}
    for key in ('date_from', 'date_to'):
        value = args.get(key, '')
        if not value:
            continue
        try:
            parsed = date.fromisoformat(value)
            if parsed.isoformat() != value or parsed.year >= 9999:
                raise ValueError()
            dates[key] = parsed
        except ValueError:
            raise ValueError('请选择有效的申诉日期。') from None
    if len(dates) == 2 and dates['date_from'] > dates['date_to']:
        raise ValueError('申诉开始日期不能晚于结束日期。')
    for key, day in dates.items():
        if key == 'date_to':
            day += timedelta(days=1)
        where.append('a.created_at >= %s' if key == 'date_from' else 'a.created_at < %s')
        params.append(datetime.combine(day, time.min, tzinfo=timezone))
    outcome = args.get('outcome', '')
    if outcome and outcome not in ('approved', 'rejected', 'cancelled'):
        raise ValueError('请选择有效的申诉处理结果。')
    if archive and outcome:
        where.append('a.status = %s')
        params.append(outcome)
    unread = args.get('unread', '')
    if unread not in ('', '0', '1'):
        raise ValueError('请选择有效的未读筛选条件。')
    if archive and unread == '1':
        where.append('''NOT EXISTS (SELECT 1 FROM inspection_issue_appeal_reads r
          WHERE r.appeal_id=a.id AND r.user_id=%s AND r.read_version >= a.updated_at)''')
        params.append(user['id'])


def appeal_notification_counts(cur, user, namespace):
    core = SimpleNamespace(**namespace) if isinstance(namespace, dict) else namespace
    where, params = appeal_scope(core, cur, user)
    predicate = ' AND '.join(where) or 'TRUE'
    cur.execute(f'''SELECT count(*) FILTER (WHERE a.status IN ('area_pending','quality_pending')) AS active,
      count(*) FILTER (WHERE a.status='area_pending') AS area_pending,
      count(*) FILTER (WHERE a.status='quality_pending') AS quality_pending,
      count(*) FILTER (WHERE a.status NOT IN ('area_pending','quality_pending') AND NOT EXISTS (
        SELECT 1 FROM inspection_issue_appeal_reads r WHERE r.appeal_id=a.id AND r.user_id=%s
        AND r.read_version >= a.updated_at)) AS unread_ended
      {APPEAL_JOINS} WHERE {predicate}''', [user['id']] + params)
    counts = dict(cur.fetchone())
    counts['total'] = counts['active'] + counts['unread_ended']
    return counts


def record_event(cur, user, issue_id, kind, old, new, reason):
    cur.execute("""INSERT INTO inspection_issue_flow_history
      (issue_id,action_type,from_status,to_status,result,note,actor_user_id,actor_username,actor_name,actor_role)
      VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
      (issue_id, kind, old, new, APPEAL_LABELS[kind], reason, user['id'], user.get('username'), user.get('real_name'), user['role']))


def register_issue_appeals(app, namespace):
    core = SimpleNamespace(**namespace)

    def run(operation):
        conn = cur = None
        try:
            user = getattr(g, 'current_user', None)
            if not user:
                return jsonify(success=False, error='请先登录。'), 401
            conn = core.get_db_connection()
            cur = conn.cursor()
            result = operation(cur, user)
            conn.commit()
            return result
        except ValueError as exc:
            if conn:
                conn.rollback()
            return jsonify(success=False, error=str(exc)), 400
        except Exception:
            if conn:
                conn.rollback()
            app.logger.exception('Issue appeal operation failed')
            return jsonify(success=False, error='申诉处理失败，请稍后重试。如仍失败请联系管理员检查数据库升级。'), 500
        finally:
            core.close_db_resources(cur, conn)

    @app.get('/api/issue-appeals')
    def list_issue_appeals():
        def operation(cur, user):
            page = max(1, int(request.args.get('page', 1)))
            size = 20
            where, params = appeal_scope(core, cur, user)
            archive = request.args.get('archive') == '1'
            where.append("a.status NOT IN ('area_pending','quality_pending')" if archive else "a.status IN ('area_pending','quality_pending')")
            stage = request.args.get('stage', '')
            if not archive and stage:
                if stage not in ACTIVE:
                    raise ValueError('请选择有效的待处理申诉阶段。')
                where.append('a.status = %s')
                params.append(stage)
            keyword = request.args.get('keyword', '').strip()[:200]
            if keyword:
                where.append('''(i.id::text = %s OR s.station_name ILIKE %s OR i.description ILIKE %s
                  OR a.reason ILIKE %s OR a.area_reason ILIKE %s OR a.quality_reason ILIKE %s)''')
                params += [keyword] + [f'%{keyword}%'] * 5
            append_list_filters(where, params, request.args, user, core.BEIJING_TZ, archive)
            joins = APPEAL_JOINS
            predicate = ' AND '.join(where) or 'TRUE'
            cur.execute(f'SELECT count(*) AS total {joins} WHERE {predicate}', params)
            total = cur.fetchone()['total']
            cur.execute(f"""SELECT a.*, i.description, i.standard_id, i.photo_path, i.status AS issue_status,
              EXTRACT(EPOCH FROM quality_effective_deadline(
                CASE WHEN a.status='area_pending' THEN 'area_review' ELSE 'quality_review' END,
                a.review_deadline_at,CASE WHEN a.review_phase=CASE WHEN a.status='area_pending' THEN 'area_review' ELSE 'quality_review' END THEN a.review_started_at END))*1000 AS review_deadline_ms,
              (SELECT CASE WHEN a.status='area_pending' THEN area_review_enabled ELSE quality_review_enabled END FROM quality_deadline_policy WHERE id=1) AS review_deadline_enabled,
              CASE WHEN a.review_phase IS NULL OR a.review_started_at < (SELECT CASE WHEN a.status='area_pending' THEN area_review_enabled_at ELSE quality_review_enabled_at END FROM quality_deadline_policy WHERE id=1)
                THEN (SELECT to_jsonb(p)||CASE WHEN a.status='area_pending' THEN p.area_review_enabled_policy ELSE p.quality_review_enabled_policy END FROM quality_deadline_policy p WHERE id=1) ELSE a.review_policy END AS review_policy,
              EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)*1000 AS server_now_ms,
              a.status NOT IN ('area_pending','quality_pending') AND NOT EXISTS (
                SELECT 1 FROM inspection_issue_appeal_reads r WHERE r.appeal_id=a.id AND r.user_id=%s
                  AND r.read_version >= a.updated_at) AS unread,
              (SELECT COALESCE(real_name,username) FROM users WHERE id=a.submitted_by) AS submitted_name,
              (SELECT COALESCE(real_name,username) FROM users WHERE id=a.area_by) AS area_name,
              (SELECT COALESCE(real_name,username) FROM users WHERE id=a.quality_by) AS quality_name,
              s.station_name, s.region, t.table_name, i.inspection_table_id,
              to_char(i.created_at,'YYYY-MM-DD HH24:MI') AS inspection_time
              {joins} WHERE {predicate} ORDER BY a.id DESC LIMIT %s OFFSET %s""", [user['id']] + params + [size, (page-1)*size])
            rows = cur.fetchall()
            cur.execute("SELECT id,username,real_name,role FROM users WHERE role='quality_safety' AND account_status='active' ORDER BY id")
            reviewers = [u.get('real_name') or u['username'] for u in cur.fetchall() if core.has_permission(cur, u, 'review_quality_appeals')]
            for row in rows:
                row['can_decide'] = can_decide(core, cur, user, row)
                row['can_view_progress'] = not (user['role'] in ('station_manager', *AREA_ROLES)
                                                and row['issue_status'] == '已销毁')
                row['notification_version'] = row['updated_at'].isoformat()
                for field in ('created_at', 'updated_at', 'area_at', 'quality_at'):
                    if row.get(field):
                        row[field] = row[field].astimezone(core.BEIJING_TZ).strftime('%Y-%m-%d %H:%M')
            response = dict(items=rows, total=total, page=page, page_size=size, quality_reviewers=reviewers,
                            counts=appeal_notification_counts(cur, user, core))
            if request.args.get('include_filters') == '1':
                scope, scope_params = appeal_scope(core, cur, user)
                # Options share the same row scope; never enumerate another area's stations or tables.
                cur.execute(f'''SELECT DISTINCT COALESCE(NULLIF(TRIM(s.region), ''), '未填写片区') AS region,
                  t.id AS table_id, t.table_name {APPEAL_JOINS}
                  WHERE {' AND '.join(scope) or 'TRUE'} ORDER BY region, table_id''', scope_params)
                options = cur.fetchall()
                response['filter_options'] = dict(
                    regions=list(dict.fromkeys(row['region'] for row in options)),
                    tables=list({row['table_id']: dict(id=row['table_id'], name=row['table_name']) for row in options}.values()),
                )
            return jsonify(**response)
        return run(operation)

    @app.post('/api/issue-appeals/<int:appeal_id>/read')
    def mark_appeal_read(appeal_id):
        def operation(cur, user):
            version = (request.get_json(silent=True) or {}).get('version')
            if not isinstance(version, str) or len(version) > 64:
                raise ValueError('请先打开需要查看的申诉记录。')
            where, params = appeal_scope(core, cur, user)
            where.append('a.id=%s')
            cur.execute(f"SELECT a.status,a.updated_at {APPEAL_JOINS} WHERE {' AND '.join(where)}", params + [appeal_id])
            appeal = cur.fetchone()
            if not appeal:
                return jsonify(error='无权查看该申诉记录。'), 403
            if appeal['status'] in ACTIVE or appeal['updated_at'].isoformat() != version:
                return jsonify(error='记录尚未结束或状态已变化，请刷新后查看。'), 409
            cur.execute('''INSERT INTO inspection_issue_appeal_reads(appeal_id,user_id,read_version)
              VALUES (%s,%s,%s) ON CONFLICT (appeal_id,user_id) DO UPDATE
              SET read_version=GREATEST(inspection_issue_appeal_reads.read_version,EXCLUDED.read_version),read_at=CURRENT_TIMESTAMP''',
              (appeal_id, user['id'], appeal['updated_at']))
            return jsonify(success=True, counts=appeal_notification_counts(cur, user, core))
        return run(operation)

    @app.post('/api/issues/<int:issue_id>/appeals')
    def submit_issue_appeal(issue_id):
        def operation(cur, user):
            if user['role'] != 'station_manager':
                return jsonify(error='只有站点账号可以发起申诉。'), 403
            reason = str((request.get_json(silent=True) or {}).get('reason') or '').strip()
            if not 1 <= len(reason) <= 4000:
                raise ValueError('请填写申诉理由，最多4000字。')
            # Lock the inspection first, matching inspection reset lock order.
            cur.execute('SELECT inspection_id FROM issues WHERE id=%s', (issue_id,))
            ref = cur.fetchone()
            if not ref:
                return jsonify(error='问题不存在。'), 404
            cur.execute('SELECT id FROM inspections WHERE id=%s FOR UPDATE', (ref['inspection_id'],))
            cur.execute("""SELECT i.*, ins.sign_status, t.table_name, t.checklist_mode FROM issues i
              JOIN inspections ins ON ins.id=i.inspection_id JOIN inspection_tables t ON t.id=i.inspection_table_id
              WHERE i.id=%s FOR UPDATE OF i""", (issue_id,))
            issue = cur.fetchone()
            if not issue:
                return jsonify(error='问题不存在或已被删除。'), 404
            if issue['station_id'] != user.get('station_id'):
                return jsonify(error='只能申诉本账号所属站点的问题。'), 403
            cur.execute('SELECT 1 FROM inspection_issue_appeal_claims WHERE issue_id=%s', (issue_id,))
            if cur.fetchone():
                return jsonify(error='每个问题只能参与一次申诉流程，该问题已发起过申诉，不能再次申诉。'), 409
            if not appeal_table_allowed(core, issue['table_name'], issue['checklist_mode']):
                raise ValueError('该检查表不支持申诉。')
            if issue['status'] != '待整改' or issue['audit_status'] != 'approved' or issue['sign_status'] != '已签名确认':
                return jsonify(error='仅已签名验收、审核通过且待整改的问题可以申诉，请刷新列表。'), 409
            cur.execute('''UPDATE issues SET quality_appeal_deadline_at=quality_appeal_deadline_at WHERE id=%s
              RETURNING NOT (SELECT appeal_enabled FROM quality_deadline_policy WHERE id=1)
                OR COALESCE(quality_effective_deadline('appeal',quality_appeal_deadline_at,quality_appeal_started_at)>CURRENT_TIMESTAMP,true) AS within_window''', (issue_id,))
            if not cur.fetchone()['within_window']:
                return jsonify(error='申诉申请期限已结束，不能再发起申诉，请继续整改。'), 409
            cur.execute("INSERT INTO inspection_issue_appeals (issue_id,status,reason,submitted_by) VALUES (%s,'area_pending',%s,%s) RETURNING id", (issue_id, reason, user['id']))
            appeal_id = cur.fetchone()['id']
            initialize_appeal_review(cur, core, appeal_id, user)
            cur.execute("SELECT set_config('app.appeal_event','1',true)")
            cur.execute("UPDATE issues SET status='申诉中' WHERE id=%s", (issue_id,))
            record_event(cur, user, issue_id, 'appeal_submitted', '待整改', '申诉中', reason)
            cur.execute("SELECT set_config('app.appeal_event','',true)")
            cur.execute('SELECT region FROM stations WHERE id=%s',(issue['station_id'],))
            region=cur.fetchone()['region']
            owners=responsible_users(cur,core,'area_pending',issue['station_id'],region,issue['inspection_table_id'])
            notify_appeal(cur,appeal_id,'area_pending',[owner['id'] for owner in owners])
            return jsonify(success=True, id=appeal_id, message='问题已进入申诉空间，等待所属片区审核反馈。')
        return run(operation)

    @app.post('/api/issue-appeals/<int:appeal_id>/decision')
    def decide_issue_appeal(appeal_id):
        def operation(cur, user):
            data = request.get_json(silent=True) or {}
            reason = str(data.get('reason') or '').strip()
            decision = data.get('decision')
            stage = data.get('stage')
            if decision not in ('approve', 'reject') or not 1 <= len(reason) <= 4000:
                raise ValueError('请选择通过或拒绝，并填写原因（最多4000字）。')
            cur.execute('SELECT issue_id FROM inspection_issue_appeals WHERE id=%s', (appeal_id,))
            ref = cur.fetchone()
            if not ref:
                return jsonify(error='申诉不存在。'), 404
            cur.execute('SELECT status FROM issues WHERE id=%s FOR UPDATE', (ref['issue_id'],))
            issue = cur.fetchone()
            if not issue:
                return jsonify(error='问题不存在或已被删除。'), 404
            cur.execute('SELECT a.*, s.region, i.inspection_table_id FROM inspection_issue_appeals a JOIN issues i ON i.id=a.issue_id JOIN stations s ON s.id=i.station_id WHERE a.id=%s FOR UPDATE OF a', (appeal_id,))
            appeal = cur.fetchone()
            if not appeal:
                return jsonify(error='申诉不存在或已被删除。'), 404
            if appeal['status'] not in ACTIVE or issue['status'] != '申诉中' or stage != appeal['status']:
                return jsonify(error='申诉已处理或阶段已变化，请刷新后查看。'), 409
            if not can_decide(core, cur, user, appeal):
                return jsonify(error='当前账号无权审核此阶段或此片区的申诉。'), 403
            initialize_appeal_review(cur, core, appeal_id, user)
            cur.execute("SELECT *,quality_effective_deadline(CASE WHEN status='area_pending' THEN 'area_review' ELSE 'quality_review' END,review_deadline_at,review_started_at)<=CURRENT_TIMESTAMP AS overdue FROM inspection_issue_appeals WHERE id=%s", (appeal_id,))
            timing = cur.fetchone()
            appeal.update(timing)
            if appeal['overdue'] and appeal['review_policy']['timeout_action'] != 'manual':
                return jsonify(error='本阶段审核期限已结束，正在等待系统按保存规则处理，请刷新查看。'), 409
            area = appeal['status'] == 'area_pending'
            prefix = 'area' if area else 'quality'
            approved = decision == 'approve'
            next_state = 'quality_pending' if area and approved else 'approved' if approved else 'rejected'
            cur.execute(f"UPDATE inspection_issue_appeals SET status=%s,{prefix}_by=%s,{prefix}_reason=%s,{prefix}_at=CURRENT_TIMESTAMP,updated_at=CURRENT_TIMESTAMP WHERE id=%s", (next_state, user['id'], reason, appeal_id))
            new_status = '申诉中' if next_state == 'quality_pending' else '已销毁' if approved else '待整改'
            cur.execute("SELECT set_config('app.appeal_event','1',true)")
            if next_state == 'approved':
                cur.execute("""UPDATE issues SET status='已销毁',audit_status='rejected',audited_by=%s,
                  audited_at=CURRENT_TIMESTAMP,audit_source='manual',is_excellent=FALSE,
                  auto_audit_rule_id=NULL,auto_audit_rule_name=NULL,auto_audit_match_summary=NULL WHERE id=%s""", (user['id'], appeal['issue_id']))
            elif next_state == 'rejected':
                cur.execute("UPDATE issues SET status='待整改' WHERE id=%s", (appeal['issue_id'],))
            else:
                capture_quality_handoff(cur, core, appeal, user)
            kind = f'appeal_{prefix}_{"approved" if approved else "rejected"}'
            record_event(cur, user, appeal['issue_id'], kind, '申诉中', new_status, reason)
            cur.execute("SELECT set_config('app.appeal_event','',true)")
            return jsonify(success=True, message=APPEAL_LABELS[kind])
        return run(operation)
