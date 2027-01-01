"""Read-only work queues. Checklist assignments narrow audit reminders, never permissions."""
from types import SimpleNamespace

from flask import jsonify, request
from area_roles import AREA_ROLES, AREA_APPEAL_REVIEW_ROLES
from issue_appeals import appeal_notification_counts, appeal_scope, APPEAL_JOINS
from schedule_task_overview import people_overview
from schedule_task_progress import INBOX_PROGRESS_SQL, params as task_params
from highlights import JOINS as HIGHLIGHT_JOINS, can_list
from roles import SUPERVISOR_ROLES

ISSUES = '/inspection/issues'
RECORDS = '/inspection/records'
HIGHLIGHTS = '/inspection/highlights'
REVIEW = '/inspection/my-reviews'
RECTIFY = '/inspection/my-rectifications'
APPEALS = '/inspection/appeals'
TEAM = '/inspection/task-overview'
STAFF = '/inspection/staff-availability'
MANAGE = '/management/workbench'
ISSUE_JOINS = """FROM issues i JOIN inspections ins ON ins.id=i.inspection_id
    JOIN stations s ON s.id=i.station_id JOIN inspection_tables t ON t.id=i.inspection_table_id"""

# Also used by the records endpoint, so following a card preserves its precise scope.
def record_predicate(kind, user, done):
    if kind == 'ready_to_sign' and user['role'] == 'station_manager' and user.get('station_id'):
        return """ins.station_id=%s AND ins.inspector_completion_status=%s
            AND COALESCE(ins.sign_status,'') <> '已签名确认'
            AND NOT EXISTS (SELECT 1 FROM issues i WHERE i.inspection_id=ins.id
                            AND COALESCE(i.audit_status,'pending')='pending')""", [user['station_id'], done]
    if kind == 'mine_pending' and user['role'] in SUPERVISOR_ROLES:
        return """ins.inspector_completion_status IS DISTINCT FROM %s
            AND (ins.inspector_id=%s OR EXISTS (SELECT 1 FROM issues i WHERE i.inspection_id=ins.id
                AND i.inspector_id=%s AND COALESCE(i.audit_status,'pending')<>'rejected'))
            AND NOT EXISTS (SELECT 1 FROM inspection_inspector_confirmations c
                WHERE c.inspection_id=ins.id AND c.inspector_id=%s AND c.confirmed_at IS NOT NULL)""", [
                    done, user['id'], user['id'], user['id']]
    return 'FALSE', []


def assignments(cur, manager):
    cur.execute("""SELECT t.id,t.table_name FROM workbench_responsibilities a
        JOIN inspection_tables t ON t.id=a.table_id WHERE a.manager_id=%s ORDER BY t.id""", (manager,))
    return cur.fetchall()


def management_data(cur):
    cur.execute("""SELECT u.id,COALESCE(NULLIF(TRIM(u.real_name),''),u.username) AS name,
        u.username, COALESCE(array_agg(a.table_id ORDER BY a.table_id)
        FILTER (WHERE a.table_id IS NOT NULL),'{}') AS table_ids
        FROM users u LEFT JOIN workbench_responsibilities a ON a.manager_id=u.id
        WHERE u.role='supervisor_manager' AND u.account_status='active'
        GROUP BY u.id ORDER BY name,u.id""")
    managers = cur.fetchall()
    cur.execute("SELECT id,table_name,checklist_mode,is_active FROM inspection_tables ORDER BY id")
    return dict(managers=managers, tables=cur.fetchall())


def save_assignment(cur, actor, manager, body):
    ids = body.get('table_ids') if isinstance(body, dict) else None
    if not isinstance(ids, list) or any(type(i) is not int or not 0 < i < 2**31 for i in ids):
        return '检查表选择无效。', 400
    cur.execute("""SELECT id FROM users WHERE id=%s AND role='supervisor_manager'
        AND account_status='active' FOR UPDATE""", (manager,))
    if not cur.fetchone():
        return '请选择有效的督导组管理人员。', 404
    current = [t['id'] for t in assignments(cur, manager)]
    if body.get('previous') != current:
        return '职责已被其他人调整，请刷新后重试。', 409
    cur.execute('SELECT id FROM inspection_tables WHERE id=ANY(%s) FOR KEY SHARE', (ids,))
    if len(cur.fetchall()) != len(set(ids)):
        return '检查表不存在，请刷新后重试。', 400
    cur.execute('DELETE FROM workbench_responsibilities WHERE manager_id=%s', (manager,))
    cur.executemany("""INSERT INTO workbench_responsibilities (manager_id,table_id,assigned_by)
                     VALUES (%s,%s,%s)""", [(manager, i, actor['id']) for i in sorted(set(ids))])
    return None


def preview_options(cur, core):
    cur.execute("""SELECT u.id,u.role,COALESCE(NULLIF(TRIM(u.real_name),''),u.username) AS name,
        s.station_name AS station FROM users u LEFT JOIN stations s ON s.id=u.station_id
        WHERE u.account_status='active' AND u.role<>'root' ORDER BY name,u.id""")
    people = cur.fetchall()
    return [dict(role=r, label=label, people=[p for p in people if p['role'] == r])
            for r, label in core.ROLE_LABELS.items() if r != 'root']


class Workbench:
    def __init__(self, cur, core, user):
        self.cur, self.core, self.user = cur, core, user
        self.role = user['role']
        self.day = core.beijing_today()
        self.perms = core.get_effective_permissions(cur, user)
        self.pages = core.fetch_page_visibility_settings(cur)
        self.data = dict(day=self.day.isoformat(), name=user.get('real_name') or user.get('username'),
                         role=self.role, label=core.ROLE_LABELS.get(self.role, '当前账号'),
                         scope='', queues=[], links=[])

    def visible(self, path):
        return self.pages.get(path, True)

    def queue(self, key, label, count, hint, path, tone='blue', unit='项', **query):
        self.data['queues'].append(dict(key=key, label=label, count=count, hint=hint, unit=unit,
                                        path=path, query=query, tone=tone))

    def records(self, kind):
        c, cur, user = self.core, self.cur, self.user
        if not self.visible(RECORDS):
            return
        predicate, params = record_predicate(kind, user, c.INSPECTION_COMPLETION_DONE)
        where = [predicate]
        if not (self.perms.get('view_all_inspection_records') or self.perms.get('limit_record_station_region_scope')):
            if not self.perms.get('view_own_inspection_records') or not user.get('station_id'):
                return
            where.append('ins.station_id=%s')
            params.append(user['station_id'])
        if not c.append_inspection_table_scope_filter(cur, user, where, params, 'ins.inspection_table_id',
                'limit_record_inspection_table_scope', self.perms):
            where.append('FALSE')
        if not c.append_station_region_scope_filter(cur, user, where, params, 's.region',
                'limit_record_station_region_scope', self.perms):
            where.append('FALSE')
        cur.execute(f"""SELECT COUNT(*) AS n, COUNT(*) FILTER (WHERE
                is_quality_deadline_table(ins.inspection_table_id) AND quality_effective_deadline('acceptance',ins.quality_accept_deadline_at,ins.quality_accept_started_at)
                <=CURRENT_TIMESTAMP AND (SELECT acceptance_enabled FROM quality_deadline_policy WHERE id=1)) AS late
            FROM inspections ins JOIN stations s ON s.id=ins.station_id WHERE {' AND '.join(where)}""", params)
        row = cur.fetchone()
        if kind == 'ready_to_sign':
            self.queue('sign', '待签名验收', row['n'], f"已逾期 {row['late']} 张 · 可直接验收", RECORDS,
                       'amber', '张', work=kind)
        else:
            self.queue('confirm', '待我确认', row['n'], '仅本人未确认的巡检记录', RECORDS, 'amber', '张', work=kind)

    def audits(self):
        c, cur, user = self.core, self.cur, self.user
        if not c.can_audit_inspection_issues(cur, user) or not can_list(c, cur, user):
            return
        assigned = assignments(cur, user['id']) if self.role == 'supervisor_manager' else []
        tables = [row['table_name'] for row in assigned]
        self.data['responsibilities'] = tables
        where, params = c.build_issue_list_visibility_scope(cur, user)
        where.append("COALESCE(i.audit_status,'pending')='pending'")
        if assigned:
            where.append('i.inspection_table_id=ANY(%s)')
            params.append([t['id'] for t in assigned])
        predicate = ' AND '.join(where)
        by_table = {}
        if self.visible(ISSUES):
            cur.execute(f"""SELECT t.table_name AS name, COUNT(*) AS total,
                COUNT(*) FILTER(WHERE {c.ISSUE_COMPLETION_SQL}=%s) AS ready
                {ISSUE_JOINS} WHERE {predicate} GROUP BY t.id""", [c.INSPECTION_COMPLETION_DONE, *params])
            for row in cur.fetchall():
                by_table[row['name']] = dict(name=row['name'], ready=row['ready'],
                                             waiting=row['total']-row['ready'], highlights=0)
            self.queue('audit', '问题待审核', sum(r['ready'] for r in by_table.values()),
                       '检查人已确认，可审核', ISSUES, 'blue', '条', work='audit', tables=tables)
            self.queue('waiting', '问题待确认', sum(r['waiting'] for r in by_table.values()),
                       '跟进检查人，尚不能审核', ISSUES, 'amber', '条', work='waiting', tables=tables)
        if self.visible(HIGHLIGHTS):
            cur.execute(f"""SELECT t.table_name AS name, COUNT(*) AS n {HIGHLIGHT_JOINS}
                WHERE {predicate} GROUP BY t.id""", params)
            for row in cur.fetchall():
                by_table.setdefault(row['name'], dict(name=row['name'], ready=0, waiting=0))['highlights'] = row['n']
            self.queue('highlights', '亮点待审核', sum(r['highlights'] for r in by_table.values()),
                       '核对亮点描述与照片', HIGHLIGHTS, 'teal', '条', work='highlight', tables=tables)
        if self.visible(ISSUES) or self.visible(HIGHLIGHTS):
            self.data['audits'] = sorted(by_table.values(), key=lambda r: (-r['ready']-r['highlights'], -r['waiting'], r['name']))

    def rectifications(self):
        if not self.visible(RECTIFY) or not self.core.can_view_rectification_queue(self.cur, self.user):
            return
        self.cur.execute("""SELECT count(*) AS n,count(*) FILTER (WHERE
            i.review_result IN ('整改不通过','整改未通过','驳回站级无法整改') OR
            (a.status='rejected' AND a.updated_at::timestamp >= COALESCE(i.review_at,'-infinity'::timestamp))) AS returned
            FROM issues i JOIN inspections ins ON i.inspection_id=ins.id
            LEFT JOIN LATERAL (SELECT status,updated_at FROM inspection_issue_appeals
                WHERE issue_id=i.id ORDER BY id DESC LIMIT 1) a ON TRUE
            WHERE i.station_id=%s AND i.status='待整改' AND i.audit_status='approved'
            AND ins.sign_status='已签名确认'""", (self.user.get('station_id'),))
        row = self.cur.fetchone()
        self.queue('rectify', '待整改', row['n'], '已签收，含退回重办', RECTIFY, 'blue', '条', work='rectify')
        self.queue('returned', '退回重办', row['returned'], '复核退回或申诉驳回', RECTIFY, 'red', '条', work='returned')

    def reviews(self):
        c, cur, user = self.core, self.cur, self.user
        if not self.visible(REVIEW) or not c.can_view_review_queue(cur, user):
            return
        scope, params = c.review_queue_scope(cur, user, actionable=True)
        cur.execute(f"""SELECT count(*) AS n, count(*) FILTER (WHERE i.rectification_at::date<=%s::date-7) AS aged
            FROM issues i WHERE {c.PENDING_REVIEW_WHERE} AND {scope}""", [self.day, *params])
        row = cur.fetchone()
        hint = {'quality_safety': '仅督导中心转交', 'non_oil': '不含等待片区或盛大复核',
                'area_account': '非油初审和退回事项', 'area_non_oil': '非油初审和退回事项'}.get(self.role, '按当前复核环节统计')
        self.queue('review', '待我复核' if self.perms.get('submit_my_issue_reviews') else '待复核', row['n'], hint, REVIEW, 'blue', '条', work='review')
        self.data['aged'] = row['aged']

    def appeals(self):
        c, cur, user = self.core, self.cur, self.user
        if not self.visible(APPEALS):
            return
        if self.role == 'station_manager':
            counts = appeal_notification_counts(cur, user, c)
            stage = 'area_pending'
            if not counts['active'] and counts['unread_ended']:
                stage = 'ended'
            elif not counts['area_pending'] and counts['quality_pending']:
                stage = 'quality_pending'
            self.queue('appeal', '申诉处理中', counts['active'], f"片区 {counts['area_pending']} · 质安部 {counts['quality_pending']} · 结案未读 {counts['unread_ended']}",
                       APPEALS, 'teal', '条', stage=stage)
            return
        if self.role in AREA_APPEAL_REVIEW_ROLES:
            stage, phase, enabled, label = 'area_pending', 'area_review', 'area_review_enabled', '申诉待初审'
        elif self.role == 'quality_safety' and self.perms.get('review_quality_appeals'):
            stage, phase, enabled, label = 'quality_pending', 'quality_review', 'quality_review_enabled', '申诉待终审'
        else:
            return
        where, params = appeal_scope(c, cur, user)
        cur.execute(f"""SELECT COUNT(*) AS n, COUNT(*) FILTER (WHERE
            (SELECT {enabled} FROM quality_deadline_policy WHERE id=1)
            AND quality_effective_deadline(%s,a.review_deadline_at,
                CASE WHEN a.review_phase=%s THEN a.review_started_at END)<=CURRENT_TIMESTAMP) AS late
            {APPEAL_JOINS} WHERE a.status=%s AND {' AND '.join(where) or 'TRUE'}""",
            [phase, phase, stage, *params])
        row = cur.fetchone()
        self.data['lateAppeals'] = row['late']
        self.queue('appeal', label, row['n'], f"按申诉时限已逾期 {row['late']} 条",
                   APPEALS, 'red' if row['late'] else 'amber', '条', stage=stage)

    def distribution(self):
        c, cur, user = self.core, self.cur, self.user
        if not self.visible(ISSUES) or not can_list(c, cur, user):
            return
        where, params = c.build_issue_list_visibility_scope(cur, user)
        where.append("i.audit_status='approved'")
        if self.role == 'station_manager':
            where.append("i.station_id=%s")
            params.append(user.get('station_id'))
        if self.role in c.ROLE_DEFAULT_CHECKLIST_SCOPES:
            where.append("i.inspection_table_id=ANY(%s)")
            params.append(c.get_role_default_inspection_table_ids(cur, self.role, include_inactive=True))
        if self.role in AREA_ROLES:
            where.append("COALESCE(NULLIF(TRIM(s.region),''),'未填写片区')=ANY(%s)")
            params.append(self.regions)
        if self.role == 'quality_safety' or self.role in AREA_APPEAL_REVIEW_ROLES:
            # Acceptance is a record-level deadline, not one deadline per issue.
            cur.execute(f"""SELECT COUNT(DISTINCT ins.id) AS late {ISSUE_JOINS}
                WHERE {' AND '.join(where)} AND is_quality_deadline_table(ins.inspection_table_id)
                AND COALESCE(ins.sign_status,'')<>'已签名确认' AND ins.inspector_completion_status=%s
                AND NOT EXISTS (SELECT 1 FROM issues p WHERE p.inspection_id=ins.id
                                AND COALESCE(p.audit_status,'pending')='pending')
                AND quality_effective_deadline('acceptance',ins.quality_accept_deadline_at,
                    ins.quality_accept_started_at)<=CURRENT_TIMESTAMP""", [*params, c.INSPECTION_COMPLETION_DONE])
            self.data['deadlines'] = dict(sign=cur.fetchone()['late'], appeal=self.data.get('lateAppeals'))
        signed = "ins.sign_status='已签名确认'" if self.role == 'station_manager' else c.ISSUE_LIST_SIGNED_SQL
        cur.execute(f"""SELECT t.table_name AS name,
            COUNT(*) FILTER (WHERE i.status='待整改' AND {signed}) AS pending,
            COUNT(*) FILTER (WHERE i.status='待复核') AS review,
            COUNT(*) FILTER (WHERE i.status IN ('已闭环','已整改')) AS closed,
            COUNT(*) FILTER (WHERE i.status='待整改' AND {signed}
                AND i.created_at::date <= %s::date-7) AS aging
            {ISSUE_JOINS} WHERE {' AND '.join(where)} AND i.status IN ('待整改','待复核','已闭环','已整改')
            GROUP BY t.id ORDER BY 2 DESC,3 DESC,1""", [self.day, *params])
        rows = [r for r in cur.fetchall() if r['pending']+r['review']+r['closed']]
        self.data['distribution'] = rows
        if self.role != 'station_manager':
            self.queue('progress', '站点待整改', sum(r['pending'] for r in rows),
                       '已签收，尚未提交整改', ISSUES, 'amber', '条', work='progress',
                       tables=[r['name'] for r in rows], regions=getattr(self, 'regions', []))
            self.queue('follow', '整改待复核', sum(r['review'] for r in rows),
                       '全部环节，含其他人办理', ISSUES, 'teal', '条', work='follow',
                       tables=[r['name'] for r in rows], regions=getattr(self, 'regions', []))

    def personal(self):
        cur, day, uid = self.cur, self.day, self.user['id']
        cur.execute(INBOX_PROGRESS_SQL + """
            SELECT scheduled_date::text AS day, mode, station_name AS station,
            COUNT(*) AS total, COUNT(*) FILTER (WHERE effective_status='pending') AS pending,
            COUNT(*) FILTER (WHERE effective_status='exception') AS exempted,
            COUNT(*) FILTER (WHERE effective_status='pending' AND unconfirmed_count>0) AS unconfirmed
            FROM visible GROUP BY scheduled_date,mode,station_id,station_name
            ORDER BY (scheduled_date=%s) DESC, scheduled_date, pending DESC, station_name""",
            (*task_params(uid, day), day))
        rows = cur.fetchall()
        self.data['tasks'] = rows
        today = [r for r in rows if r['day'] == day.isoformat()]
        pending = sum(r['pending'] for r in today)
        self.queue('today', '今日派工', sum(r['total'] for r in today),
                   f"{len(today)} 站次 · 还需完成 {pending} 项", 'inbox', 'teal')
        self.queue('backlog', '往期未完成', sum(r['pending'] for r in rows)-pending,
                   '按排班待办范围统计', 'inbox', 'amber')
        cur.execute("""SELECT u.participates_in_scheduling AS enabled,a.available,d.assignments FROM users u
            LEFT JOIN staff_availability a ON a.user_id=u.id AND a.day=%s
            LEFT JOIN staff_daily_teams d ON d.day=%s WHERE u.id=%s""", (day, day, uid))
        row = cur.fetchone()
        group = next((item for item in (row['assignments'] or []) if item['id'] == uid), None)
        self.data['availability'] = ('不参与排班' if not row['enabled'] else
            (group.get('group_name') or ('现场巡检' if group['mode']=='offline' else '视频巡检'))
            if group else '没空' if row['available'] is False else '有空待排')
        if self.visible(STAFF) and self.perms.get('view_staff_availability'):
            self.data['links'].append(dict(label='个人档期', path=STAFF))
        if self.visible('/inspection/register') and self.perms.get('submit_inspections'):
            self.data['links'].append(dict(label='巡检登记', path='/inspection/register'))

    def team(self):
        if not self.visible(TEAM):
            return
        detail = self.perms.get('view_schedule_task_overview')
        members = []
        for person in people_overview(self.cur, self.day):
            buckets = person['buckets']
            def count(field, prefix):
                return sum(r[field] for k, r in buckets.items() if k.startswith(prefix))
            members.append(dict(id=person['id'], name=person['name'], today=count('total', 'today'),
                                pending=count('pending', 'today'), completed=count('completed', 'today'),
                                exempted=count('exempted', 'today'), backlog=count('pending', 'history')))
        self.data['team'] = {k: sum(r[k] for r in members)
                             for k in ('today', 'pending', 'completed', 'exempted', 'backlog')}
        if self.role == 'supervisor_manager':
            team = self.data['team']
            self.queue('team', '团队未完成', team['pending'] + team['backlog'],
                       f"今日 {team['pending']} 项 · 往期 {team['backlog']} 项", 'team', 'teal')
        if detail:
            self.data['members'] = sorted([r for r in members if r['pending'] or r['backlog']],
                                           key=lambda r: -r['pending']-r['backlog'])
            self.data['links'].append(dict(label='待办总览', path=TEAM))

    def build(self):
        c, role, user = self.core, self.role, self.user
        if role in ('root', 'supervisor_manager'):
            self.audits()
            self.team()
        if role in SUPERVISOR_ROLES:
            self.personal()
            self.records('mine_pending')
        if role == 'station_manager':
            self.data['scope'] = user.get('station_name') or '本站'
            self.records('ready_to_sign')
            self.rectifications()
        if role in AREA_ROLES:
            self.regions = sorted(c.non_oil_area_review_regions(self.cur, user))
            self.data['scope'] = '、'.join(self.regions) or '未绑定片区'
        self.reviews()
        self.appeals()
        if role in AREA_ROLES or role in c.ROLE_DEFAULT_CHECKLIST_SCOPES or role == 'station_manager':
            self.distribution()
        if self.visible(MANAGE) and self.perms.get('manage_workbench'):
            self.data['links'].append(dict(label='工作台管理', path=MANAGE))
        return self.data


def register_workbench(app, namespace):
    core = SimpleNamespace(**namespace)

    @app.get('/api/workbench')
    def my_workbench():
        actor = core.get_current_request_user()
        preview = request.args.get('preview')
        if preview is not None and not core.is_root_user(actor):
            return jsonify(error='仅系统管理员可预览其他账号。'), 403
        conn = cur = None
        try:
            conn = core.get_db_connection()
            cur = conn.cursor()
            user = actor
            if preview is not None:
                target = request.args.get('preview', type=int)
                user = core.get_user_by_id(cur, target) if target and 0 < target < 2**31 else None
                if not user or user.get('account_status') != 'active' or user['role'] == 'root':
                    return jsonify(error='请选择有效的业务账号。'), 400
            data = Workbench(cur, core, user).build()
            if core.is_root_user(actor) and preview is None:
                data['roles'] = preview_options(cur, core)
            return jsonify(**data, preview=preview is not None)
        finally:
            core.close_db_resources(cur, conn)

    @app.get('/api/management/workbench')
    @app.put('/api/management/workbench/<int:manager>')
    def manage_workbench(manager=None):
        actor = core.get_current_request_user()
        conn = cur = None
        try:
            conn = core.get_db_connection()
            cur = conn.cursor()
            if not core.has_permission(cur, actor, 'manage_workbench'):
                return jsonify(error='无权配置工作台职责。'), 403
            if manager is not None:
                error = save_assignment(cur, actor, manager, request.get_json(silent=True))
                if error:
                    message, status = error
                    return jsonify(error=message), status
            result = management_data(cur)
            conn.commit()
            return jsonify(result)
        finally:
            core.close_db_resources(cur, conn)
