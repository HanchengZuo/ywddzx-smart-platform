"""Resolve a report's fixed checklist combination from its actual issue pool."""


def _usage(cur, kind, names, start, end):
    # Detect before optional exclusions. Empty visits and earlier cumulative
    # rectifications don't supply fields to the current issue library.
    day = "i.created_at::date" if kind == "non_oil" else "COALESCE(ins.inspection_date::date,i.created_at::date)"
    confirmed = "AND ins.inspector_completion_status='已确认完成'" if kind in ("non_oil", "equipment_facilities") else ""
    station_filter = ""
    params = [list(names), start, end]
    if kind == "quality_measurement":
        station_filter = "WHERE station_id IN (SELECT station_id FROM pool WHERE name=%s)"
        params.append("计量稽查检查表（现场）")
    cur.execute(f"""
        WITH pool AS (
            SELECT i.station_id, REPLACE(t.table_name,'加油站','') AS name,
                   COALESCE(i.checklist_version_id,r.checklist_version_id,ins.checklist_version_id) AS version_id,
                   {day} AS day
            FROM issues i JOIN inspections ins ON ins.id=i.inspection_id
            JOIN stations s ON s.id=i.station_id
            JOIN inspection_tables t ON t.id=i.inspection_table_id
            LEFT JOIN checklist_standard_registry r ON r.standard_id=i.standard_id
                AND r.inspection_table_id=t.id AND i.checklist_version_id IS NULL
            WHERE REPLACE(t.table_name,'加油站','')=ANY(%s)
                AND {day}>=%s AND {day}<%s AND i.audit_status='approved' {confirmed}
        )
        SELECT name,version_id,count(*) AS count,min(day)::text AS first,max(day)::text AS last
        FROM pool {station_filter}
        GROUP BY name,version_id ORDER BY min(day),version_id
    """, params)
    return cur.fetchall()


def resolve(cur, kind, names, start, end):
    cur.execute("""
        SELECT REPLACE(t.table_name,'加油站','') AS name, t.id AS table_id,
            t.is_active AS enabled, t.active_version_id, v.id AS version_id,
            v.version_number, v.version_name,
            ARRAY(SELECT f->>'field_label' FROM jsonb_array_elements(v.fields) f) AS fields
        FROM inspection_tables t LEFT JOIN inspection_checklist_versions v ON v.inspection_table_id=t.id
        WHERE REPLACE(t.table_name,'加油站','')=ANY(%s)
    """, (list(names),))
    versions = {}
    tables = {name: dict(name=name, enabled=False, active=None, usage=[]) for name in names}
    for row in cur.fetchall():
        if row['version_id'] is None:
            continue
        table = tables[row['name']]
        table['enabled'] = row['enabled']
        versions[row['version_id']] = row
        if row['active_version_id'] == row['version_id']:
            table['active'] = _edition(row)

    cur.execute("""SELECT profile_key,bindings FROM inspection_report_config_profiles
                   WHERE report_type=%s ORDER BY profile_key DESC""", (kind,))
    profiles = []
    for row in cur.fetchall():
        bindings = {b['table_name']: b for b in row['bindings']}
        if bindings.keys() != tables.keys():
            continue
        items = []
        for name in names:
            binding = bindings[name]
            current = versions.get(binding['version_id'])
            if not current or current['name'] != name or any(
                current[k] != binding[k] for k in ('table_id', 'version_number', 'fields')
            ):
                break
            items.append(dict(binding, version_name=current['version_name']))
        else:
            active = all(versions[b['version_id']]['active_version_id'] == b['version_id'] for b in items)
            profiles.append(dict(key=row['profile_key'], bindings=items, active=active))

    for item in _usage(cur, kind, names, start, end):
        row = versions.get(item['version_id'])
        edition = _edition(row) if row and row['name'] == item['name'] else {}
        tables[item['name']]['usage'].append(dict(item, **edition))

    reasons = []
    required = {}
    for name, table in tables.items():
        usage = table['usage']
        if len(usage) > 1:
            labels = '、'.join(_label(u) for u in usage)
            reasons.append(f"{name}的问题横跨多个检查表版本（{labels}），请缩短日期范围或分段生成。")
            continue
        target = usage[0] if usage else table['active']
        if not target or not target.get('version_number'):
            reasons.append(f"{name}无法确定问题版本。" if usage else f"{name}没有可用的默认版本。")
            continue
        required[name] = target['version_id']

    matched = ''
    if not reasons:
        for profile in profiles:
            if all(required[b['table_name']] == b['version_id'] for b in profile['bindings']):
                matched = profile['key']
                break
        if not matched:
            labels = '、'.join(name + ' ' + _label(versions[vid]) for name, vid in required.items())
            reasons.append(f"尚无适配以下检查表版本及字段的专属配置：{labels}。请调整日期范围或先适配新版本。")
    return dict(tables=list(tables.values()), profiles=profiles, matched_key=matched,
                active_key=next((p['key'] for p in profiles if p['active']), ''),
                reason=' '.join(reasons))


def _edition(row):
    return {k: row[k] for k in ('version_id', 'version_number', 'version_name')}


def _label(row):
    return f"V{row['version_number']}" if row.get('version_number') else "版本未知"


def select(state, key=None, *, preview=False):
    if not preview and state['reason']:
        raise ValueError("暂不能生成报告：" + state['reason'])
    key = key or state['matched_key']
    if not preview and key != state['matched_key']:
        raise ValueError("专属配置与本次问题的检查表版本不一致，请重新匹配后再生成。")
    for profile in state['profiles']:
        if profile['key'] == key:
            return {'key': key, 'bindings': profile['bindings']}
    raise ValueError("找不到对应的检查表版本配置，请刷新后重试。")


def scoped(rows, profile):
    ids = {binding['version_id'] for binding in profile['bindings']}
    return [row for row in rows if row.get('checklist_version_id') in ids]


def catalog_ids(cur, key):
    cur.execute("SELECT bindings FROM inspection_report_config_profiles WHERE profile_key=%s", (key,))
    profile = cur.fetchone()
    return {b['version_id'] for b in profile['bindings']} if profile else set()
