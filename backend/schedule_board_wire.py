"""Opt-in, lossless schedule board payload with shared cell metadata."""
import json

WIRE_FORMAT = 'shared-v1'
REF_FIELDS = ('assignees', 'completed_inspectors', 'pending_inspectors', 'plan_team', 'video_exception')
DEFAULTS = dict(status='unassigned', assignees=[], completed_inspectors=[], pending_inspectors=[],
                plan_team=None, video_exception=None, applicable=True, unavailable_reason='',
                record_count=0, last_inspection_date=None, unconfirmed_count=0, pending_confirmation_count=0,
                revision=0, updated_by_name='', updated_at='', scheduled_date=None, overdue=False)


def pack_schedule_board(board):
    shared = []
    lookup = {}
    rows = []
    keys = [c['key'] for c in board['columns']]
    for row in board['rows']:
        packed = []
        for key in keys:
            cell = {}
            for field, value in row['cells'][key].items():
                if field == 'row_locked' and value == row['locked']:
                    continue
                if field in DEFAULTS and value == DEFAULTS[field]:
                    continue
                if field in REF_FIELDS:
                    identity = json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(',', ':'))
                    if identity not in lookup:
                        lookup[identity] = len(shared)
                        shared.append(value)
                    value = lookup[identity]
                cell[field] = value
            packed.append(cell)
        rows.append(dict(row, cells=packed))
    return dict(board, rows=rows, wire=dict(format=WIRE_FORMAT, shared=shared, reference_fields=REF_FIELDS, cell_defaults=DEFAULTS))
