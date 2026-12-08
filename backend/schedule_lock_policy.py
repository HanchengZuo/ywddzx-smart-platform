"""Global station-lock exemptions; applied only to scheduling, not inspection records."""
import logging

from flask import g, jsonify, request

from schedule_common import ScheduleConflict, lock_schedule

MANAGE_LOCK_POLICY = 'manage_inspection_schedule_lock_policy'


def lock_policy_rules(cur):
    cur.execute('SELECT exempt_table_ids,revision FROM inspection_schedule_lock_policy WHERE id=1')
    row = cur.fetchone()
    return frozenset(row['exempt_table_ids']), row['revision']


def register_schedule_lock_policy(app, *, connect, has_permission, table_columns):
    @app.route('/api/management/inspection-schedule', methods=['GET', 'PUT'])
    def management_inspection_schedule():
        actor = getattr(g, 'current_user', None)
        if not actor:
            return jsonify(success=False, error='请先登录。'), 401
        conn = cur = None
        try:
            conn = connect()
            cur = conn.cursor()
            if not has_permission(cur, actor, MANAGE_LOCK_POLICY):
                raise PermissionError('当前账号无权管理巡检排班规则。')
            cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='10s'")
            saving = request.method == 'PUT'
            if saving:
                lock_schedule(cur)
            exempt, revision = lock_policy_rules(cur)
            checklists = {}
            for mode in ('offline', 'online', 'annual'):
                for column in table_columns(cur, mode, lock=saving):
                    if (uid := column['table_id']) is not None:
                        item = checklists.setdefault(uid, dict(id=uid, name=column['full_name'], modes=[]))
                        item['modes'].append(mode)
            if saving:
                data = request.get_json(silent=True)
                ids = data.get('exempt_table_ids') if isinstance(data, dict) else None
                allowed_ids = checklists.keys() | exempt
                if (not isinstance(ids, list) or len(ids) > len(allowed_ids)
                        or any(type(uid) is not int or uid not in allowed_ids for uid in ids)
                        or len(set(ids)) != len(ids)):
                    raise ValueError('请选择有效且不重复的排班检查表。')
                if type(data.get('revision')) is not int or data['revision'] != revision:
                    raise ScheduleConflict('排班规则已被其他用户修改，请刷新后再保存。')
                if set(ids) != exempt:
                    cur.execute('''UPDATE inspection_schedule_lock_policy SET exempt_table_ids=%s,
                      revision=revision+1,updated_by=%s,updated_at=CURRENT_TIMESTAMP WHERE id=1''',
                                (sorted(ids), actor['id']))
                    cur.execute('''INSERT INTO inspection_schedule_lock_events(before_ids,after_ids,actor_id,actor_name)
                      VALUES(%s,%s,%s,%s)''', (sorted(exempt), sorted(ids), actor['id'],
                      actor.get('real_name') or actor.get('username') or str(actor['id'])))
                    exempt, revision = frozenset(ids), revision+1
            cur.execute('''SELECT to_char(p.updated_at,'YYYY-MM-DD HH24:MI:SS') AS updated_at,
              COALESCE(NULLIF(TRIM(u.real_name),''),u.username) AS updated_by
              FROM inspection_schedule_lock_policy p LEFT JOIN users u ON u.id=p.updated_by WHERE p.id=1''')
            metadata = cur.fetchone()
            conn.commit()
            response = jsonify(success=True, checklists=list(checklists.values()), exempt_table_ids=sorted(exempt),
                               revision=revision, **metadata)
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        except (ValueError, PermissionError) as exc:
            if conn:
                conn.rollback()
            return jsonify(success=False, error=str(exc)), (
                409 if isinstance(exc, ScheduleConflict) else 403 if isinstance(exc, PermissionError) else 400
            )
        except Exception:
            if conn:
                conn.rollback()
            logging.exception('Could not load or save the inspection schedule lock policy')
            return jsonify(success=False, error='巡检排班规则暂时无法处理，请稍后重试。'), 500
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
