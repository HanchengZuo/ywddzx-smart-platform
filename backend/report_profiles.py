"""Resolve a report's fixed checklist combination from its actual issue pool."""
from itertools import product


# Availability is determined by implemented panels, not the existence of a
# settings row. 18.4 also copied V1 settings to two unimplemented service panels.
IMPLEMENTED = {
    'quality_measurement-v1', 'safety_quality-v1', 'finance-v1',
    'equipment_facilities-v1', 'on_site_service-v1', 'non_oil-v1',
}
GROUP_PURCHASE = '非油合规性检查（团购）'
NON_OIL_ONSITE = '非油检查表（现场）'


def _combinations(cur, kind, tables, versions):
    cur.execute("""SELECT profile_key,bindings FROM inspection_report_config_profiles
                   WHERE report_type=%s ORDER BY profile_key""", (kind,))
    configured = {}
    for profile in cur.fetchall():
        if profile['profile_key'] not in IMPLEMENTED:
            continue
        bindings = {b['table_name']: b for b in profile['bindings']}
        if bindings.keys() != tables.keys():
            continue
        for name, binding in bindings.items():
            current = versions.get(binding['version_id'])
            if not current or current['name'] != name or any(
                current[k] != binding[k] for k in ('table_id', 'version_number', 'fields')
            ):
                break
        else:
            configured[tuple(bindings[name]['version_id'] for name in tables)] = profile['profile_key']
            if kind == 'non_oil' and profile['profile_key'] == 'non_oil-v1':
                configured[(bindings[NON_OIL_ONSITE]['version_id'],)] = profile['profile_key']

    choices = []
    for name, table in tables.items():
        editions = [v for v in versions.values() if v['name'] == name]
        # A paused table can still appear in historical data. Also offer
        # the remaining enabled tables without that table for newer periods.
        if len(tables) > 1 and not table['enabled']:
            editions.append(None)
        choices.append(editions)

    options = []
    for combination in product(*choices):
        rows = [v for v in combination if v]
        if not rows:
            continue
        ids = tuple(v['version_id'] for v in rows)
        config_key = configured.get(ids, '')
        complete = len(rows) == len(tables)
        key = config_key if config_key and complete else 'versions-' + '-'.join(map(str, ids))
        active = all(
            (v is None and not table['enabled']) or
            (v is not None and (table['enabled'] or len(tables) == 1) and v['version_id'] == v['active_version_id'])
            for v, table in zip(combination, tables.values())
        )
        bindings = [dict(_edition(v), table_id=v['table_id'], table_name=v['name'], fields=v['fields']) for v in rows]
        options.append(dict(key=key, config_key=config_key, bindings=bindings, active=active))
    return options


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
        ORDER BY v.version_number DESC, v.id DESC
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

    profiles = _combinations(cur, kind, tables, versions)

    for item in _usage(cur, kind, names, start, end):
        row = versions.get(item['version_id'])
        edition = _edition(row) if row and row['name'] == item['name'] else {}
        tables[item['name']]['usage'].append(dict(item, **edition))

    reasons = []
    required = {}
    for name, table in tables.items():
        usage = table['usage']
        if len(tables) > 1 and not usage and not table['enabled'] and table['active']:
            table['omitted'] = True
            continue
        if len(usage) > 1:
            labels = '、'.join(_label(u) for u in usage)
            reasons.append(f"{name}的问题横跨多个检查表版本（{labels}），请缩短日期范围或分段生成。")
            continue
        target = usage[0] if usage else table['active']
        if not target or not target.get('version_number'):
            reasons.append(f"{name}无法确定问题版本。" if usage else f"{name}没有可用的默认版本。")
            continue
        required[name] = target['version_id']

    matched = detected = ''
    if not reasons:
        for profile in profiles:
            if required == {b['table_name']: b['version_id'] for b in profile['bindings']}:
                detected = profile['key']
                if profile['config_key']:
                    matched = detected
                break
        if not matched:
            labels = '、'.join(name + ' ' + _label(versions[vid]) for name, vid in required.items())
            reasons.append(f"尚无适配以下检查表版本及字段的专属配置：{labels}。请调整日期范围或先适配新版本。"
                           if labels else "本期没有可匹配的检查表。")
    return dict(tables=list(tables.values()), profiles=profiles, matched_key=matched, detected_key=detected,
                active_key=next((p['key'] for p in profiles if p['active'] and p['config_key']), ''),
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
            if not profile['config_key']:
                raise ValueError("所选检查表版本尚未配置专属面板，不能生成报告。")
            return {'key': key, 'bindings': profile['bindings']}
    raise ValueError("找不到对应的检查表版本配置，请刷新后重试。")


def scoped(rows, profile):
    ids = {binding['version_id'] for binding in profile['bindings']}
    return [row for row in rows if row.get('checklist_version_id') in ids]


def catalog_ids(cur, key):
    cur.execute("SELECT bindings FROM inspection_report_config_profiles WHERE profile_key=%s", (key,))
    profile = cur.fetchone()
    return {b['version_id'] for b in profile['bindings']} if profile else set()
