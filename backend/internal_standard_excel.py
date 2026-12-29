"""Editable internal standards and separate, read-only library exports."""
from hashlib import sha256
from io import BytesIO
import json
import re
import standard_numbers

from itsdangerous import BadData, URLSafeTimedSerializer
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from checklist_standard_excel import check_archive, InvalidTemplate


DATA = '内部规范'
GUIDE = '填写说明'
BASE = ['内部规范ID', '规范内容', '外部规范ID', '状态']
MAX_ROWS = 10000


def headers(groups):
    return BASE + ['标签：' + g['group_name'] for g in groups]


def format_row(item, groups):
    links = sorted({int(link['external_standard_id']) for link in item['linked_externals']})
    tags = {}
    for tag in item['custom_tags']:
        tags.setdefault(tag['group_name'], []).append(tag['tag_name'])
    return [item['internal_standard_id'], item['content'], '、'.join(map(standard_numbers.display, links)),
            '启用' if item['is_active'] else '停用',
            *['\n'.join(sorted(tags.get(g['group_name'], []))) for g in groups]]


def _write_sheet(sheet, labels, widths, rows):
    sheet.freeze_panes = 'B2'
    sheet.sheet_view.showGridLines = False
    sheet.print_title_rows = '1:1'
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.page_setup.orientation = 'landscape'
    sheet.page_setup.fitToWidth = 1
    sheet.page_setup.fitToHeight = 0
    line = Side(style='thin', color='A6BDCB')
    grid = Border(left=line, right=line, top=line, bottom=line)
    centered = Alignment(horizontal='center', vertical='center', wrap_text=True)
    prose = Alignment(horizontal='left', vertical='center', wrap_text=True, indent=1)
    heading = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
    identifier = Font(name='微软雅黑', size=11, bold=True, color='125969')
    body = Font(name='微软雅黑', size=11, color='193752')
    for index, width in enumerate(widths, 1):
        column = sheet.column_dimensions[get_column_letter(index)]
        column.width = width
        column.number_format = '@'
    for number, row in enumerate([labels, *rows], 1):
        lines = 1
        for col, value in enumerate(row, 1):
            if len(value) > 32767:
                raise ValueError(f'第 {number} 行内容超过 Excel 单元格容量，请先拆分。')
            cell = sheet.cell(number, col, value)
            # Untrusted user content must never become executable spreadsheet formulas.
            cell.data_type = 's'
            cell.number_format = '@'
            cell.border = grid
            cell.alignment = centered if number == 1 or col in (1, 4) else prose
            cell.font = heading if number == 1 else identifier if col == 1 else body
            fill = 'F1F7FA' if number % 2 else 'FFFFFF'
            if number == 1:
                fill = '125969'
            elif col == 4:
                fill = 'DCF5EC' if value == '启用' else 'F0F1F4'
            cell.fill = PatternFill('solid', fgColor=fill)
            capacity = widths[col - 1] - 5
            lines = max(lines, sum(1 + len(line) * 2 // capacity for line in value.split('\n')))
        sheet.row_dimensions[number].height = min(409, 17 + lines * 19)


def workbook(items, groups, *, editable):
    book = Workbook()
    sheet = book.active
    sheet.title = DATA if editable else '巡检规范库'
    labels = headers(groups)
    widths = [24, 68, 32, 14] + [24] * len(groups)
    rows = [format_row(item, groups) for item in items]
    if not editable:
        labels.append('关联检查表')
        widths.append(48)
        for row, item in zip(rows, items):
            row.append('\n'.join(f"{standard_numbers.display(link['external_standard_id'])} · {link['inspection_table_name']}"
                                 for link in item['linked_externals']))
    _write_sheet(sheet, labels, widths, rows)
    sheet.auto_filter.ref = sheet.dimensions
    if editable:
        guide = [
            ('停用与封存', '停用后永久封存，不可修改、删除或重新启用。已封存行请原样保留或从文件中移除。新版请另起一行，绑定已启用的外部规范。'),
            ('更新规范', '保留内部规范ID，修改整行。删除行不会删除库内规范；仅清空标签会解除该组关联。'),
            ('新增规范', '内部规范ID留空，系统自动编号。规范内容必填，最多 3000 字；状态填启用或停用，新增留空默认启用。'),
            ('外部规范ID', '至少填写一个有效 ID，多个用顿号或换行分隔。不同内部规范可共用外部 ID。'),
            ('自定义标签', '请按下方可选值填写，一个标签一行。新增标签请先在系统维护，再导出。'),
            ('导入前检查', '请勿更改表头、工作表或列顺序。仅粘贴值，不使用公式、合并单元格；最多 10000 行、5 MB。'),
            ('确认写入', '先上传预览，核对差异后确认。导入不更改规范库来源、标签配置或外部规范内容。'),
        ]
        guide.extend((g['group_name'], t['tag_name']) for g in groups for t in g['tags'])
        _write_sheet(book.create_sheet(GUIDE), ['填写说明 / 标签群组', '操作说明 / 可选标签'], [30, 98], guide)
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output


def _split(value):
    return [part.strip() for part in re.split(r'[,，、;；\s]+', value) if part.strip()]


def _parse(cells, groups, existing, seen_codes, seen_new):
    labels = headers(groups)
    if any(c.value is not None for c in cells[len(labels):]):
        raise ValueError('模板列之外存在数据。')
    for cell, label in zip(cells, labels):
        if cell.data_type in ('f', 'e', 'd', 'b'):
            raise ValueError(f'「{label}」请使用文本或数字，不支持公式、日期、布尔或错误值。')
    values = [str(c.value).strip() if c.value is not None else '' for c in cells[:len(labels)]]
    values.extend([''] * (len(labels) - len(values)))
    code, content, links, status, *tag_cells = values
    code = code.upper()
    if code:
        if code not in existing:
            raise ValueError(f'内部规范 ID「{code}」不存在，新增时请留空。')
        if code in seen_codes:
            raise ValueError(f'内部规范 ID「{code}」重复。')
        seen_codes.add(code)
    if not content or len(content) > 3000:
        raise ValueError('规范内容必填且不能超过 3000 字。')
    if not code and not status:
        status = '启用'
    if status not in ('启用', '停用'):
        raise ValueError('状态应为「启用」或「停用」。')
    ids = [standard_numbers.decode(n) for n in _split(links)]
    if not ids or any(not re.fullmatch('[0-9]{1,18}', n) for n in ids):
        raise ValueError('至少绑定一条外部规范，多个 ID 用顿号分隔。')
    ids = sorted(map(int, ids))
    if len(ids) != len(set(ids)):
        raise ValueError('同一行不能重复绑定相同外部规范。')
    tag_ids, normalized = [], []
    for group, value in zip(groups, tag_cells):
        options = {t['tag_name']: t['id'] for t in group['tags']}
        names = [n.strip() for n in value.splitlines() if n.strip()]
        if len(names) != len(set(names)):
            raise ValueError(f"「{group['group_name']}」的标签重复。")
        for name in names:
            if name not in options:
                raise ValueError(f"「{group['group_name']}」没有标签「{name}」，多个标签请换行分隔。")
            tag_ids.append(options[name])
        normalized.append('\n'.join(sorted(names)))
    row = [code, content, '、'.join(map(str, ids)), status, *normalized]
    if not code:
        key = tuple(row[1:])
        if key in seen_new:
            raise ValueError('与已有规范或其他新增行完全相同，请勿重复新增。')
        seen_new.add(key)
    return row, ids, tag_ids


def plan_import(data, items, groups, external):
    existing = {item['internal_standard_id']: item for item in items}
    previous = {code: format_row(item, groups) for code, item in existing.items()}
    seen_codes, seen_new = set(), {tuple(row[1:]) for row in previous.values()}
    labels = headers(groups)
    counts = dict(created=0, updated=0, unchanged=0, errors=0)
    changes, errors, writes = [], [], []
    try:
        check_archive(data)
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            if set(book.sheetnames) != {DATA, GUIDE}:
                raise InvalidTemplate('请上传管理页导出的 Excel，保留「内部规范」与「填写说明」两张工作表。')
            sheet = book[DATA]
            sheet.reset_dimensions()
            rows = sheet.iter_rows()
            header = next(rows, ())
            if ([c.value for c in header[:len(labels)]] != labels or
                    any(c.value is not None for c in header[len(labels):])):
                raise InvalidTemplate('表头或标签群组已变化，请重新导出，勿增删、移动或改名。')
            for number, cells in enumerate(rows, 2):
                if number > MAX_ROWS + 1:
                    raise InvalidTemplate('超过 10000 行，请清理多余行或分批上传。')
                if all(c.value is None for c in cells):
                    continue
                try:
                    row, ids, tags = _parse(cells, groups, existing, seen_codes, seen_new)
                    code = row[0]
                    # Archived dependencies may no longer exist. Allow an unchanged
                    # export to round-trip, but never let it replace an archived row.
                    if code and not existing[code]['is_active']:
                        if row != previous[code]:
                            raise ValueError(f'内部规范「{code}」已封存，不可修改或重新启用。')
                    else:
                        for identifier in ids:
                            if identifier not in external:
                                raise ValueError(f'外部规范 ID「{identifier}」不存在。')
                            if external[identifier].get('is_active') is False or external[identifier].get('standard_enabled') is False:
                                raise ValueError(f'外部规范 ID「{identifier}」或所属版本已停用，请选择启用中的规范。')
                except ValueError as exc:
                    counts['errors'] += 1
                    errors.append({'row': number, 'message': str(exc)})
                    continue
                code, content, _, status = row[:4]
                before = previous.get(code, [''] * len(labels))
                diff = [{'label': label, 'before': old, 'after': new}
                        for label, old, new in zip(labels, before, row) if old != new]
                if not diff:
                    counts['unchanged'] += 1
                    continue
                action = 'updated' if code else 'created'
                counts[action] += 1
                changes.append({'row': number, 'code': code, 'action': action, 'fields': diff})
                writes.append(dict(code=code, content=content, active=status == '启用',
                                   external_ids=ids, tag_ids=tags))
        finally:
            book.close()
    except InvalidTemplate:
        raise
    except Exception as exc:
        raise InvalidTemplate('无法读取 Excel，请使用未加密的 .xlsx 原模板。') from exc
    if not sum(counts.values()):
        raise InvalidTemplate('未找到规范数据，请在「内部规范」第 2 行起填写。')
    return dict(counts=counts, changes=changes, errors=errors), writes


def assign_codes(writes, existing, prefix_for):
    """Use the same pinyin prefix + sequence as manual entry without querying per row."""
    prefixes = [None if w['code'] else prefix_for(w['content'])[:80] for w in writes]
    counters = {prefix: 0 for prefix in prefixes if prefix}

    def reserve(code):
        # Prefixes can themselves end in digits (e.g. a device model).
        for i in range(len(code) - 1, 0, -1):
            if not code[i].isdigit():
                break
            if code[:i] in counters:
                counters[code[:i]] = max(counters[code[:i]], int(code[i:]))

    for code in existing:
        reserve(code)
    result = []
    for change, prefix in zip(writes, prefixes):
        code = change['code']
        if not code:
            code = f'{prefix}{counters[prefix] + 1}'
            reserve(code)
        result.append(code)
    if len(set(result)) != len(result) or any(not w['code'] and c in existing for c, w in zip(result, writes)):
        raise ValueError('生成的内部规范 ID 冲突，请重新核对文件。')
    return result


def verify_preview(secret, actor, data, items, groups, writes, token=None):
    serializer = URLSafeTimedSerializer(secret, salt='internal-standards-excel-v1')
    state = [(i['id'], format_row(i, groups), i['updated_at']) for i in items]
    digest = sha256(data)
    digest.update(json.dumps([actor, state, groups, writes], sort_keys=True, default=str).encode())
    if token is None:
        return serializer.dumps(digest.hexdigest())
    try:
        if serializer.loads(token, max_age=900) == digest.hexdigest():
            return
    except BadData:
        pass
    raise ValueError('预览已过期，或文件、规范库发生变化，请重新上传并核对。')
