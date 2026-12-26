"""Persistent staff field-lead qualifications, scoped to rostered students."""
import logging

from flask import g, jsonify, request

from schedule_common import lock_schedule


def can_lead(person):
    return person['position'] == '管理人员' or (
        person['position'] == '大学生' and person.get('staff_student_leader') is True)


def is_field_leader(person):
    return bool(person and person['mode'] == 'offline' and person['leader_id'] == person['id'])


def register_staff_leadership(app, *, connect, has_permission, roster_people, view, edit):
    @app.route('/api/staff-availability/student-leaders', methods=['GET', 'PUT'])
    def student_leadership():
        actor = getattr(g, 'current_user', None)
        if not actor:
            return jsonify(success=False, error='请先登录。'), 401
        conn = cur = None
        try:
            conn = connect()
            cur = conn.cursor()
            if not (has_permission(cur, actor, view) and has_permission(cur, actor, edit)):
                raise PermissionError('当前账号无权配置督导组组员带队资格。')
            cur.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='10s'")
            saving = request.method == 'PUT'
            if saving:
                lock_schedule(cur)
            students = [p for p in roster_people(cur, lock=saving) if p['position'] == '大学生']
            if saving:
                data = request.get_json(silent=True)
                if not isinstance(data, dict) or type(data.get('id')) is not int or type(data.get('enabled')) is not bool:
                    raise ValueError('请选择人员和有效的带队资格。')
                student = next((p for p in students if p['id'] == data['id']), None)
                if not student:
                    raise ValueError('仅可为名单中已绑定启用账号的督导组组员配置带队资格。')
                enabled = data['enabled']
                if student['staff_student_leader'] != enabled:
                    cur.execute('UPDATE users SET staff_student_leader=%s WHERE id=%s', (enabled, student['id']))
                    cur.execute('''INSERT INTO staff_student_leader_events(user_id,enabled,actor_id,actor_name)
                      VALUES(%s,%s,%s,%s)''', (student['id'],enabled,actor['id'],
                      actor.get('real_name') or actor.get('username') or str(actor['id'])))
                    student['staff_student_leader'] = enabled
            conn.commit()
            response = jsonify(success=True, students=[
                {key: person[key] for key in ('id','display_name','binding','has_driving_permit','staff_student_leader')}
                for person in students
            ])
            response.headers['Cache-Control'] = 'private, no-store'
            return response
        except (ValueError, PermissionError) as exc:
            if conn:
                conn.rollback()
            return jsonify(success=False,error=str(exc)), 403 if isinstance(exc, PermissionError) else 400
        except Exception:
            if conn:
                conn.rollback()
            logging.exception('Could not load or save student field-lead qualifications')
            return jsonify(success=False,error='督导组组员带队资格暂时无法处理，请稍后重试。'), 500
        finally:
            if cur:
                cur.close()
            if conn:
                conn.close()
