"""Allowlisted list ordering. SQL identifiers never come from request values."""

COMMON = {
    'id': 'i.id', 'time': 'i.created_at', 'month': "DATE_TRUNC('month', i.created_at)",
    'station': 's.station_name', 'region': 's.region', 'station_manager': 's.station_manager_name',
}
ISSUES = {
    **COMMON, 'inspection_table_name': 't.table_name', 'inspector': 'issue_inspector.real_name',
    'standard_id': 'i.standard_id', 'internal_standard_id': 'i.internal_standard_id',
    'rectification_result': 'i.rectification_result', 'review_result': 'i.review_result',
    'rectification_at': 'i.rectification_at', 'review_at': 'i.review_at',
    'excellent': 'i.is_excellent', 'audit': 'i.audit_status',
}
PHOTOS = {**COMMON, 'inspector': "COALESCE(NULLIF(u.real_name,''),u.username)"}
HIGHLIGHTS = {**PHOTOS, 'inspection_table_name': 't.table_name', 'status': 'i.audit_status'}
HISTORY = {key: 'log.' + key for key in (
    'triggered_at', 'issue_reference_id', 'station_name', 'external_standard_id', 'rule_name', 'decision'
)}
CERTIFICATES = {key: key for key in ('station_name', 'certificate_name', 'expiry_date', 'status', 'updated_at')}
GROUPS = {'month': 'record_month', 'station': 'station_name', 'count': 'issue_total'}


def ordering(source, fields, default='i.id DESC', hide_inspector=False):
    key = source.get('sort_by') if source else None
    if not isinstance(key, str) or key not in fields or (key == 'inspector' and hide_inspector):
        return default
    direction = source.get('sort_dir')
    if direction not in ('asc', 'desc'):
        return default
    return f'{fields[key]} {direction.upper()} NULLS LAST, {default}'
