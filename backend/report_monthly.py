"""Calendar-month report inputs. Reading for comparison must not run analysis or write results."""
import hashlib
import json
from datetime import date, timedelta

from report_months import valid_report_month

TYPES = frozenset({'safety_quality', 'finance', 'equipment_facilities', 'non_oil'})


def calendar_options(options, month=None):
    """Translate legacy ranges to the month to which their snapshot was assigned."""
    selected = month or str(options.get('date_to') or '')[:7]
    if not valid_report_month(selected) or selected[:4] in ('0000', '9999'):
        raise ValueError('请选择报告月份，格式为 YYYY-MM。')
    start = date.fromisoformat(selected + '-01')
    next_month = (start + timedelta(days=31)).replace(day=1)
    return {**options, 'date_from': start.isoformat(), 'date_to': (next_month - timedelta(days=1)).isoformat()}


def _classifications(mapping):
    # Classification authors and save timestamps are not inputs to the report.
    return {key: {field: value for field, value in row.items() if field not in ('updated_at', 'updated_by_name')}
            for key, row in mapping.items()}


def signature(kind, start, profile, inputs):
    evidence = dict(inputs)
    if kind == 'non_oil':
        for key in ('categories', 'key_categories'):
            evidence[key] = _classifications(inputs[key])
        evidence.pop('selected')  # already represented by all rows and exclusions
        evidence['excluded'] = sorted(inputs['excluded'])
    elif kind == 'equipment_facilities':
        evidence['excluded'] = sorted(inputs['excluded'])
        evidence['topics'] = sorted((k, i, v) for (k, i), v in inputs['topics'].items())
    elif kind == 'safety_quality':
        # Effective requirements and phrases are signed in settings.
        evidence.pop('catalog')
    raw = json.dumps([1, kind, start, profile, evidence], sort_keys=True, default=str,
                     ensure_ascii=False, separators=(',', ':'))
    return hashlib.sha256(raw.encode()).hexdigest()


def visits(core, cur, user, kind, start, end, options):
    # The non-oil template uses the registration date, not the planned inspection date.
    non_oil = kind == 'non_oil'
    day = 'ins.created_at::date' if non_oil else 'COALESCE(ins.inspection_date::date,ins.created_at::date)'
    where = [f'{day}>=%s', f'{day}<%s', "REPLACE(t.table_name,%s,'')=ANY(%s)",
             "ins.inspector_completion_status='已确认完成'"]
    params = [start, end, core.DISPLAY_REMOVED_STATION_PHRASE,
              list(core.INSPECTION_REPORT_TYPE_CONFIGS[kind]['target_tables'])]
    if not core.append_inspection_table_scope_filter(cur, user, where, params, 'ins.inspection_table_id',
            'limit_plan_inspection_table_scope', permissions=core.REPORT_SHARED_SCOPE_PERMISSIONS):
        return []
    if not core.append_station_region_scope_filter(cur, user, where, params, 's.region',
            'limit_plan_station_region_scope', permissions=core.REPORT_SHARED_SCOPE_PERMISSIONS):
        return []
    core.append_inspection_report_station_filter(where, params, 'ins.station_id', options)
    cur.execute(f"""SELECT ins.id AS inspection_id, ins.station_id, s.station_name, s.region, s.address,
            t.table_name, {day} AS report_date
        FROM inspections ins JOIN stations s ON s.id=ins.station_id
        JOIN inspection_tables t ON t.id=ins.inspection_table_id
        WHERE {' AND '.join(where)}
        ORDER BY {day},s.region NULLS LAST,s.station_name,ins.id""", params)
    return [dict(row) for row in cur.fetchall()]


def read_inputs(core, cur, user, kind, start, end, options):
    """Both the cache check and the worker consume these same queries, with the same data scope."""
    if kind == 'safety_quality':
        from safety_report_analysis import load_settings, normalize_settings
        saved = options.get('safety_settings')
        settings = normalize_settings(saved if saved is not None else load_settings(cur)['settings'])
        rows, checked, _ = core.fetch_safety_report_inputs(cur, user, start, end)
        historical, _, history = core.fetch_safety_report_inputs(cur, user, start, end, cumulative=True)
        return dict(rows=rows, visits=checked, historical=historical, history=history, settings=settings,
                    catalog=core.fetch_safety_standard_catalog(cur, user))

    _, source = core.resolve_inspection_report_source_selection(cur, user, kind, start, end, options)
    if kind == 'finance':
        rows = core.fetch_monthly_issue_rows(cur, user, start, end, kind, options)
        return dict(source=source, rows=rows)
    if kind == 'equipment_facilities':
        from equipment_report_settings import load, reference
        rows = core.fetch_monthly_issue_rows(cur, user, start, end, kind, options)
        ids = [row['id'] for row in rows]
        return dict(source=source, rows=rows, visits=visits(core, cur, user, kind, start, end, options),
                    excluded=core.equipment_issue_exclusions(cur, ids),
                    topics=core.equipment_analysis.load_overrides(cur, ids),
                    settings=load(cur)['settings'], catalog=reference(cur, core.fetch_equipment_report_catalog(cur, user)))
    if kind != 'non_oil':
        raise ValueError('不支持该月报类型。')
    previous = core.resolve_non_oil_rectification_period(start, options)
    rows = core.fetch_non_oil_report_issue_rows(cur, user, start, end, options)
    rules = core.read_non_oil_rules(cur)
    excluded = core.get_non_oil_report_excluded_issue_ids(cur, [row['id'] for row in rows])
    excluded |= core.match_non_oil_rules(cur, rows, rules)
    selected = core.filter_non_oil_report_issue_rows(rows, excluded)
    ids = [row['id'] for row in selected]
    policy = core.non_oil_key_settings(cur)
    key_map = core.get_non_oil_key_issue_classification_map(cur, ids)
    return dict(source=source, rows=rows, selected=selected, excluded=excluded, rules=rules, policy=policy,
                categories=core.get_non_oil_report_classification_map(cur, ids),
                key_categories=core.key_rules.effective_map(selected, key_map, policy),
                previous_period=previous,
                previous=core.fetch_non_oil_report_issue_rows(cur, user, *previous, {}, apply_station_filter=False),
                visits=visits(core, cur, user, kind, start, end, options))
