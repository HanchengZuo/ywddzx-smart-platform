"""Store panoramas: photo registrations without checklist or workflow state."""
import logging

from flask import jsonify, request

from area_roles import AREA_ROLES
from highlights import photo_filters, photo_export_options

PERMISSION = 'view_store_panoramas'
JOINS = """FROM inspection_store_panoramas i
    JOIN stations s ON s.id=i.station_id
    JOIN users u ON u.id=i.inspector_id"""
EXPORT_COLUMNS = [
    ('便利店全景ID', 'display_id'), ('检查月度', 'month'), ('检查时间', 'time'),
    ('站点所属地', 'region'), ('站点名称', 'station'), ('站点负责人', 'station_manager'),
    ('站点负责人手机号', 'station_manager_phone'), ('检查人员', 'inspector'),
    ('检查人员手机号', 'inspector_phone'), ('便利店全景描述', 'description'), ('便利店全景照片', 'issue_photo'),
]


def station_scope(core, cur, user):
    if user['role'] == 'station_manager':
        return ['s.id=%s'], [user.get('station_id')]
    if user['role'] in AREA_ROLES:
        # Use the account binding only, never fall back to a shared role template.
        regions = core.get_user_station_region_scope_overrides(cur, user['id'], 'limit_issue_station_region_scope')
        if len(regions) != 1:
            return ['FALSE'], []
        return ['TRIM(s.region)=%s'], [regions[0]]
    return [], []


def filters(core, cur, user, source):
    if not core.has_permission(cur, user, PERMISSION):
        raise PermissionError('当前账号无权查看便利店全景。')
    where, params = station_scope(core, cur, user)
    return photo_filters(core, cur, user, source, where, params, panorama=True)


def media_access(core, cur, user, path):
    """None means this is an ordinary issue photo; use the existing media policy."""
    paths = [path, '/' + path]
    cur.execute('SELECT 1 FROM inspection_store_panoramas WHERE photo_path=ANY(%s) LIMIT 1', (paths,))
    if not cur.fetchone():
        return None
    if not core.has_permission(cur, user, PERMISSION):
        return False
    where, params = station_scope(core, cur, user)
    where.append('i.photo_path=ANY(%s)')
    cur.execute(f"SELECT 1 {JOINS} WHERE {' AND '.join(where)} LIMIT 1", [*params, paths])
    return bool(cur.fetchone())


def fetch_rows(cur, where, params, hide, page=None, size=None, source=None):
    from table_order import ordering, PHOTOS
    order = ordering(source, PHOTOS, 'i.created_at DESC,i.id DESC', hide)
    contact = '' if hide else "COALESCE(NULLIF(u.real_name,''),u.username) AS inspector, u.phone AS inspector_phone,"
    limit = ''
    if page is not None:
        limit = ' LIMIT %s OFFSET %s'
        params = [*params, size, (page-1)*size]
    cur.execute(f"""SELECT i.id, 'QJ'||i.id AS display_id, i.description, i.photo_path,
        to_char(i.created_at,'YYYY-MM') AS month, to_char(i.created_at,'YYYY-MM-DD HH24:MI') AS time,
        {contact} s.station_name AS station, s.region, s.station_manager_name AS station_manager,
        s.station_manager_phone {JOINS} WHERE {where} ORDER BY {order}{limit}""", params)
    return [dict(r) for r in cur.fetchall()]


def export_options(raw):
    return photo_export_options(raw, EXPORT_COLUMNS, 'store_panoramas')


def export_rows(core, cur, user, options, *, query=None, ids=None, check_only=False):
    where, params = filters(core, cur, user, query or {})
    fields = options['include_fields']
    if not any(fields.values()):
        raise ValueError('请至少选择一个导出字段。')
    hide = core.should_hide_inspector_contact_info(cur, user)
    if hide and (fields.get('inspector') or fields.get('inspector_phone')):
        raise PermissionError('当前账号不能导出检查人员信息。')
    if ids is not None:
        where = f'({where}) AND i.id=ANY(%s)'
        params = [*params, ids]
    if check_only:
        cur.execute(f'SELECT i.id {JOINS} WHERE {where}', params)
        rows = cur.fetchall()
    else:
        rows = fetch_rows(cur, where, params, hide)
    if ids is not None and {r['id'] for r in rows} != set(ids):
        raise PermissionError('全景记录或可见范围已变化，请重新筛选后导出。')
    if not check_only:
        for row in rows:
            row['issue_photo'] = row['photo_path']
            row['inspection_table_name'] = '便利店全景'
        return rows


def create(core, conn, cur, user):
    if not core.has_permission(cur, user, 'submit_inspections'):
        raise PermissionError('当前账号无权登记便利店全景。')
    station = int(request.form.get('station_id') or 0)
    description = request.form.get('description', '便利店全景').strip()
    photo = request.files.get('photo')
    if not station or not description or len(description) > 10000 or not photo or not photo.filename:
        raise ValueError('请选择站点、填写全景描述（不超过10000字）并上传照片。')
    where, params = station_scope(core, cur, user)
    where.append('s.id=%s')
    cur.execute(f"SELECT s.region FROM stations s WHERE {' AND '.join(where)}", [*params,station])
    row = cur.fetchone()
    if not row or not core.is_station_region_allowed_for_user(cur, user, row['region'], 'limit_issue_station_region_scope'):
        raise PermissionError('无权登记该站点的便利店全景。')
    path = core.save_uploaded_file(photo, 'issues')
    try:
        cur.execute("""INSERT INTO inspection_store_panoramas (station_id,inspector_id,description,photo_path)
                       VALUES (%s,%s,%s,%s) RETURNING id""", (station,user['id'],description,path))
        identifier = 'QJ' + str(cur.fetchone()['id'])
        conn.commit()
    except Exception:
        core.remove_storage_file(path)
        raise
    return jsonify(success=True, id=identifier, message=f'便利店全景 {identifier} 已登记。')


def register(app, core):
    @app.route('/api/store-panoramas', methods=['GET','POST'])
    @app.get('/api/store-panoramas/filter-options', defaults={'options': True})
    def store_panoramas(options=False):
        conn = cur = None
        try:
            user = core.get_current_request_user()
            conn = core.get_db_connection()
            cur = conn.cursor()
            if request.method == 'POST':
                return create(core, conn, cur, user)
            where, params = filters(core, cur, user, {} if options else request.args)
            hide = core.should_hide_inspector_contact_info(cur, user)
            if options:
                cur.execute(f"""SELECT array_agg(DISTINCT s.region) AS regions,
                    array_agg(DISTINCT s.station_name) AS stations,
                    array_agg(DISTINCT s.station_manager_name) AS managers,
                    array_agg(DISTINCT COALESCE(NULLIF(u.real_name,''),u.username)) AS inspectors
                    {JOINS} WHERE {where}""", params)
                data = {k:sorted(v for v in values or [] if v) for k,values in cur.fetchone().items()}
                if hide:
                    data['inspectors'] = []
                return jsonify(**data, hide_inspector_contact=hide)
            page, size = core.normalize_page_args(request.args.get('page'), request.args.get('page_size') or 20)
            cur.execute(f'SELECT count(*) AS total {JOINS} WHERE {where}', params)
            total = cur.fetchone()['total']
            page = min(page, max(1, (total + size - 1) // size))
            return jsonify(success=True, items=fetch_rows(cur, where, params, hide, page, size, request.args),
                           total=total, page=page, page_size=size)
        except PermissionError as exc:
            return jsonify(error=str(exc)), 403
        except (ValueError, TypeError) as exc:
            return jsonify(error=str(exc)), 400
        except Exception:
            logging.exception('Store panorama request failed')
            return jsonify(error='便利店全景处理失败，请稍后重试。'), 500
        finally:
            core.close_db_resources(cur, conn)
