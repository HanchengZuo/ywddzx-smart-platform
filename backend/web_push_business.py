"""Business events use existing recipients and the station signature badge criterion."""
from types import SimpleNamespace
from zoneinfo import ZoneInfo
from psycopg2.extras import RealDictCursor
from web_push_outbox import enqueue_business

SOURCES = (
    dict(key='feedback_accepted', menu='系统反馈', name='反馈已采纳', recipient='反馈提交人',
         trigger='管理员将反馈从未采纳改为已采纳', rule='每次采纳提醒一次；取消采纳或反馈被删除后，跳过尚未投递的推送。'),
    dict(key='feedback_comment', menu='系统反馈', name='反馈有新讨论', recipient='反馈提交人',
         trigger='其他用户在反馈下发布讨论', rule='每条新讨论提醒一次；本人回复不提醒，讨论删除后跳过尚未投递的推送。'),
    dict(key='non_oil_review',menu='我的待复核问题 / 我的待整改问题',name='非油问题复核流转',
         recipient='当前环节有办理权限的所属片区、非油事业部、盛大或本站账号',
         trigger='站点提交整改、片区复核、终审转交/驳回、现场复核及片区退站',
         rule='每次流转按事件去重并留痕；阶段或权限变化后不再发送过期待办推送。'),
    dict(key='daily_schedule',menu='巡检排班 / 今日安排',name='今日巡检安排',recipient='被分配的督导组管理人员与督导组组员本人',
         trigger='人员分组和站点派工均已保存；未来安排在当日提醒',
         rule='北京时间08:00至20:00推送。连续调整合并，外勤同组同方案合发，内勤按本人站点发送；相同方案不重复提醒。'),
    dict(key='appeal_area',menu='申诉空间',name='待片区处理申诉',recipient='站点所属片区有权初审的片区经理和安全专员',
         trigger='站点成功提交申诉',rule='按现有片区归属匹配，不扩大数据权限。'),
    dict(key='appeal_quality',menu='申诉空间',name='待质安部处理申诉',recipient='拥有申诉终审权限的有效质安部账号',
         trigger='片区通过并转入质安部（含时限规则自动通过）',rule='只通知具备终审权限的账号。'),
    dict(key='quality_review_handoff',menu='我的待复核问题',name='督导中心转交复核',recipient='同时具备查看待复核和提交复核权限的有效质安部账号',
         trigger='督导中心将质安部所属检查表的待复核问题转交',rule='每轮转交仅通知一次；待办已处理或权限变化后跳过未投递推送。'),
    dict(key='inspection_signature',menu='巡检记录',name='待站经理签名验收',recipient='对应站点的有效站点角色账号',
         trigger='检查人确认完成且所有问题审核结束，记录尚未签名',rule='与菜单红点一致；适用时附上质安验收截止时间。'),
)


def notify_feedback(cur, feedback, comment=None):
    uid = feedback['created_by']
    if not uid or (comment and comment['created_by'] == uid):
        return
    subject = f"反馈 #{feedback['id']}「{feedback['title']}」"
    if comment:
        source = 'feedback_comment'
        key = f"feedback_comment:{comment['id']}"
        title = '你的反馈有新讨论'
        body = f"{comment['author_name']} 在你的{subject}下发表了讨论。"
        hint = '你的系统反馈有新讨论，请登录查看。'
    else:
        source = 'feedback_accepted'
        key = f"feedback_accepted:{feedback['id']}:{feedback['accepted_token']}"
        title = '你的反馈已被采纳'
        body = f"你提交的{subject}已被采纳，感谢你的反馈。"
        hint = '你的系统反馈已被采纳，请登录查看。'
    enqueue_business(cur, event_key=key, source=source, entity_id=feedback['id'],
                     title=title, body=body, recipients=[uid], action_path='/feedback', push_hint=hint)


def quality_review_recipients(cur, has_permission):
    cur.execute("SELECT id, role FROM users WHERE role='quality_safety' AND account_status='active' ORDER BY id")
    return [user['id'] for user in cur.fetchall() if all(
        has_permission(cur, user, key) for key in ('view_my_review_issues', 'submit_my_issue_reviews')
    )]


def notify_quality_review(cur, issue, event_id, recipients):
    enqueue_business(cur, event_key=f"quality_review:{event_id}", source='quality_review_handoff',
        entity_id=issue['id'], title='督导中心转交问题复核',
        body=f"{issue['station_name']} · {issue['table_name']} · 问题 #{issue['id']} 已转交质安部。请查看转交原因并办理复核。",
        recipients=recipients, action_path='/inspection/my-reviews',
        push_hint='督导中心有事项转交质安部复核，请登录办理。')


def recipient_resolver(*, can_sign, has_permission, normalize_region, region_scope, quality_table_ids=None):
    policy=SimpleNamespace(can_sign_inspection_records=can_sign,has_permission=has_permission,
        normalize_station_region_value=normalize_region,get_effective_station_region_scope_values=region_scope,
        is_inspection_table_allowed_for_user=lambda cur, user, table_id, key: bool(quality_table_ids and table_id in quality_table_ids(cur)))
    def resolve(cur, stage, scope_id, region, inspection_table_id=None):
        if stage == 'quality_review':
            return quality_review_recipients(cur, has_permission) if quality_table_ids and scope_id in quality_table_ids(cur) else []
        from quality_deadlines import responsible_users
        return [user['id'] for user in responsible_users(cur,policy,stage,scope_id,region,inspection_table_id)]
    return resolve


def notify_appeal(cur, appeal_id, stage, recipients):
    cur.execute('''SELECT a.id,a.issue_id,a.status,s.station_name,t.table_name
      FROM inspection_issue_appeals a JOIN issues i ON i.id=a.issue_id
      JOIN stations s ON s.id=i.station_id JOIN inspection_tables t ON t.id=i.inspection_table_id WHERE a.id=%s''',(appeal_id,))
    appeal=cur.fetchone()
    if not appeal or appeal['status']!=stage:
        return
    area=stage=='area_pending'
    label='待片区处理申诉' if area else '待质安部处理申诉'
    enqueue_business(cur,event_key=f'appeal:{appeal_id}:{stage}',source='appeal_area' if area else 'appeal_quality',
        entity_id=appeal_id,title=label,
        body=f"{appeal['station_name']}的问题 #{appeal['issue_id']}（{appeal['table_name']}）"+
             ('已提交申诉，请所属片区及时初审。' if area else '经片区通过，已转入质安部终审，请及时处理。'),
        recipients=recipients,action_path='/inspection/appeals',push_hint=label+'，请登录申诉空间及时处理。')


def signature_record(cur, identifier):
    cur.execute('''SELECT ins.id,ins.station_id,ins.inspection_date,ins.inspection_table_id,
      s.station_name,s.region,t.table_name,
      COALESCE(ins.inspector_completion_status,'待检查人确认')='已确认完成'
        AND COALESCE(ins.sign_status,'待签名确认')<>'已签名确认'
        AND NOT EXISTS(SELECT 1 FROM issues i WHERE i.inspection_id=ins.id AND COALESCE(i.audit_status,'pending')='pending') AS ready
      FROM inspections ins JOIN stations s ON s.id=ins.station_id JOIN inspection_tables t ON t.id=ins.inspection_table_id
      WHERE ins.id=%s''',(identifier,))
    return cur.fetchone()


def process_signature_changes(connect, recipients, limit=50):
    conn=connect()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute('SELECT pg_try_advisory_xact_lock(12331001) AS acquired')
            if not cur.fetchone()['acquired']:
                conn.commit();return 0
            cur.execute("SET LOCAL lock_timeout='3s'")
            cur.execute("SET LOCAL statement_timeout='15s'")
            # Do not lock invalidations before inspections: audit writers lock in that order.
            cur.execute('''SELECT inspection_id,max(id) AS revision FROM web_push_signature_changes
              GROUP BY inspection_id ORDER BY min(id) LIMIT %s''',(limit,))
            candidates=cur.fetchall()
            for change in sorted(candidates,key=lambda entry:entry['inspection_id']):
                identifier=change['inspection_id']
                cur.execute('SELECT * FROM web_push_signature_state WHERE inspection_id=%s',(identifier,))
                previous=cur.fetchone()
                cur.execute('SELECT id FROM inspections WHERE id=%s FOR UPDATE SKIP LOCKED',(identifier,))
                if not cur.fetchone():
                    continue
                record=signature_record(cur,identifier)
                if not record: continue
                episode=previous['episode'] if previous else 0
                if record['ready'] and (not previous or not previous['ready'] or previous['station_id']!=record['station_id']):
                    episode+=1
                    cur.execute('SELECT refresh_quality_acceptance(%s)',(identifier,))
                    cur.execute('''SELECT CASE WHEN is_quality_deadline_table(inspection_table_id) THEN
                      quality_effective_deadline('acceptance',quality_accept_deadline_at,quality_accept_started_at) END AS deadline
                      FROM inspections WHERE id=%s''',(identifier,))
                    deadline=cur.fetchone()['deadline']
                    suffix=''
                    if deadline:
                        formatted=deadline.astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')
                        suffix=f'本记录适用质安签名验收时限，请于北京时间 {formatted} 前完成；逾期系统将自动验收并留痕，可能涉及后续考核。'
                    enqueue_business(cur,event_key=f'inspection:{identifier}:{episode}',source='inspection_signature',
                        entity_id=identifier,title='巡检记录待签名验收',
                        body=f"{record['station_name']} · {record['table_name']} · {record['inspection_date']}，巡检记录 #{identifier} 的问题审核已结束，请前往巡检记录完成签名验收。"+suffix,
                        recipients=recipients(cur,'acceptance',record['station_id'],record['region']),action_path='/inspection/records',
                        push_hint='有巡检记录待签名验收。'+(suffix or '请登录巡检记录及时办理。'))
                cur.execute('''INSERT INTO web_push_signature_state(inspection_id,ready,station_id,episode) VALUES(%s,%s,%s,%s)
                  ON CONFLICT(inspection_id) DO UPDATE SET ready=EXCLUDED.ready,station_id=EXCLUDED.station_id,episode=EXCLUDED.episode''',
                  (identifier,record['ready'],record['station_id'],episode))
                # A concurrently committed change is not consumed by this older snapshot.
                cur.execute('DELETE FROM web_push_signature_changes WHERE inspection_id=%s AND id<=%s',(identifier,change['revision']))
        conn.commit();return len(candidates)
    except Exception:
        conn.rollback();raise
    finally:
        conn.close()


def delivery_allowed(cur, message, user_id, recipients):
    if message['source'] == 'feedback_accepted':
        # Match this particular acceptance, not a later re-acceptance of the same thread.
        cur.execute("""SELECT 1 FROM system_feedbacks WHERE id=%s AND created_by=%s
                       AND 'feedback_accepted:' || id::text || ':' || to_char(accepted_at,'YYYYMMDDHH24MISSUS') = %s""",
                    (message['entity_id'], user_id, message['event_key']))
        return bool(cur.fetchone())
    if message['source'] == 'feedback_comment':
        cur.execute("""SELECT 1 FROM system_feedbacks f JOIN system_feedback_comments c ON c.feedback_id=f.id
                       WHERE f.id=%s AND f.created_by=%s AND 'feedback_comment:' || c.id::text = %s""",
                    (message['entity_id'], user_id, message['event_key']))
        return bool(cur.fetchone())
    if message['source']=='non_oil_review':
        import app
        from non_oil_notifications import delivery_allowed as non_oil_allowed
        return non_oil_allowed(cur, message, user_id, vars(app))
    if message['source']=='quality_review_handoff':
        cur.execute("""SELECT inspection_table_id FROM issues WHERE id=%s
          AND status='待复核' AND audit_status='approved'
          AND 'quality_review:' || quality_review_handoff_id::text = %s""",
          (message['entity_id'],message['event_key']))
        record=cur.fetchone()
        return bool(record and user_id in recipients(cur,'quality_review',record['inspection_table_id'],None))
    if message['source']=='daily_schedule':
        from web_push_schedule import delivery_allowed as schedule_allowed
        return schedule_allowed(cur,message,user_id)
    if message['source']=='inspection_signature':
        record=signature_record(cur,message['entity_id'])
        return bool(record and record['ready'] and user_id in recipients(cur,'acceptance',record['station_id'],record['region']))
    if message['source'] in ('appeal_area','appeal_quality'):
        stage='area_pending' if message['source']=='appeal_area' else 'quality_pending'
        cur.execute('''SELECT a.status,i.station_id,s.region,i.inspection_table_id FROM inspection_issue_appeals a
          JOIN issues i ON i.id=a.issue_id JOIN stations s ON s.id=i.station_id WHERE a.id=%s''',(message['entity_id'],))
        record=cur.fetchone()
        return bool(record and record['status']==stage and user_id in recipients(
            cur,stage,record['station_id'],record['region'],record['inspection_table_id']))
    return False
