"""Independent global policies for station locks and pending task visibility."""
import logging

from flask import g, jsonify, request

from schedule_common import ScheduleConflict, lock_schedule
from schedule_calendar import MANAGE_CALENDAR

MANAGE_LOCK_POLICY = 'manage_inspection_schedule_lock_policy'
MANAGE_PENDING_POLICY = 'manage_inspection_schedule_pending_policy'


def lock_policy_rules(cur):
    cur.execute('SELECT exempt_table_ids,revision FROM inspection_schedule_lock_policy WHERE id=1')
    row = cur.fetchone()
    return frozenset(row['exempt_table_ids']), row['revision']


def pending_policy(cur, actor, changes=None):
    if changes is not None:
        if type(changes.get('current_cycle_only')) is not bool or type(changes.get('revision')) is not int:
            raise ValueError('请选择有效的待办显示范围。')
        cur.execute('''UPDATE inspection_schedule_pending_policy
            SET current_cycle_only=%s,revision=revision+1,updated_by=%s,updated_at=CURRENT_TIMESTAMP
            WHERE id=1 AND revision=%s''', (changes['current_cycle_only'], actor['id'], changes['revision']))
        if not cur.rowcount:
            raise ScheduleConflict('待办显示范围已被其他用户修改，请重新读取。')
    cur.execute('''SELECT p.current_cycle_only,p.revision,to_char(p.updated_at,'YYYY-MM-DD HH24:MI:SS') AS updated_at,
        COALESCE(NULLIF(TRIM(u.real_name),''),u.username) AS updated_by
        FROM inspection_schedule_pending_policy p LEFT JOIN users u ON u.id=p.updated_by WHERE p.id=1''')
    return dict(cur.fetchone())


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
            can_lock = has_permission(cur, actor, MANAGE_LOCK_POLICY)
            can_pending = has_permission(cur, actor, MANAGE_PENDING_POLICY)
            can_calendar = has_permission(cur, actor, MANAGE_CALENDAR)
            if not (can_lock or can_pending or can_calendar):
                raise PermissionError('当前账号无权管理巡检排班规则。')
            cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='10s'")
            saving = request.method == 'PUT'
            data = request.get_json(silent=True) if saving else {}
            if not isinstance(data, dict):
                raise ValueError('排班规则格式不正确。')
            save_pending = saving and 'current_cycle_only' in data
            if save_pending and not can_pending:
                raise PermissionError('当前账号无权修改待办显示范围。')
            if saving and (not save_pending or 'exempt_table_ids' in data) and not can_lock:
                raise PermissionError('当前账号无权修改整站锁定规则。')
            if save_pending and 'exempt_table_ids' in data:
                raise ValueError('请分别保存待办显示范围和整站锁定规则。')
            pending = pending_policy(cur, actor, data if save_pending else None) if can_pending else None
            if save_pending or not can_lock:
                conn.commit()
                response = jsonify(success=True, can_manage_lock=can_lock, pending_policy=pending,
                                   can_manage_calendar=can_calendar)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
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
                ids = data.get('exempt_table_ids')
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
            response = jsonify(success=True, can_manage_lock=True, pending_policy=pending,
                               can_manage_calendar=can_calendar,
                               checklists=list(checklists.values()), exempt_table_ids=sorted(exempt),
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
