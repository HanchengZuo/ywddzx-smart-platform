"""Version-bound, append-only Excel exchange for external standards."""
import hashlib
import hmac
import json
import re
import standard_numbers
from unicodedata import east_asian_width
from datetime import date, datetime, time
from io import BytesIO
from zipfile import ZipFile

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.utils import get_column_letter
from psycopg2 import sql
from psycopg2.extras import Json, execute_values


MAX_UPLOAD = 5 * 1024 * 1024
MAX_ROWS = 1000
DATA_SHEET = '规范数据'
GUIDE_SHEET = '填写说明'
MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class InvalidTemplate(ValueError):
    pass


def _sheet_name(name, version, used):
    base = re.sub(r'[\\/:*?\[\]]', '_', name).strip(" '") or '检查表'
    index = 1
    while True:
        suffix = f' v{version}' + (f' ({index})' if index > 1 else '')
        title = base[:31 - len(suffix)].rstrip() + suffix
        if title.casefold() not in used:
            used.add(title.casefold())
            return title
        index += 1


def _text_width(line):
    return sum(2 if east_asian_width(c) in 'WFA' else 1 for c in line)


def make_export(editions, sanitize):
    """A readable reference workbook, distinct from the signed import template."""
    def text(value):
        clean = ILLEGAL_CHARACTERS_RE.sub('', sanitize(str(value)) if value is not None else '')
        if len(clean) > 32767:
            raise ValueError('规范内容超过 Excel 单元格上限，无法完整导出。')
        return clean if clean.strip() else '-'

    def font(color, size=10, bold=False):
        return Font(name='微软雅黑', size=size, color=color, bold=bold)

    book = Workbook()
    book.remove(book.active)
    book.properties.title = '检查表外部规范'
    book.properties.creator = '业务督导中心数智管理平台'
    edge = Side(style='thin', color='CDDDE5')
    border = Border(left=edge, right=edge, top=edge, bottom=edge)
    center = Alignment(horizontal='center', vertical='center', wrap_text=True)
    left = Alignment(horizontal='left', vertical='center', wrap_text=True, indent=1)
    zebra = [PatternFill('solid', fgColor=c) for c in ('FFFFFF', 'F3F8FB')]
    body_font = font('243B50')
    used = set()
    for edition in editions:
        name = text(edition['table_name'])
        number = edition['version_number']
        active = edition['is_active']
        accent = '08756C' if active else '506784'
        status = '当前启用' if active else '历史 / 未启用'
        sheet = book.create_sheet(_sheet_name(name, number, used))
        sheet.sheet_properties.tabColor = accent
        sheet.sheet_view.showGridLines = False
        sheet.freeze_panes = 'B4'
        sheet.print_title_rows = '1:3'
        sheet.sheet_properties.pageSetUpPr.fitToPage = True
        sheet.page_setup.orientation = 'landscape'
        sheet.page_setup.fitToWidth = 1
        sheet.page_setup.fitToHeight = 0
        sheet.oddFooter.center.text = '第 &P 页 / 共 &N 页'
        fields = edition['fields']
        rows = edition['rows']
        labels = ['外部规范ID', *(text(f['field_label']) for f in fields)]
        values = [[standard_numbers.display(r['standard_id']) if int(r['standard_id']) >= standard_numbers.PAGE
                   else int(r['standard_id']), *(text(r[f['field_key']]) for f in fields)] for r in rows]
        subtitles = [
            (f'{name}    /    v{number}', '15344B', font('FFFFFF', 14, True)),
            (f"{status}    ·    {text(edition['version_name'])}    ·    {len(rows)} 条外部规范",
             'E8F5F2' if active else 'EDF2F8', font(accent, 10, True)),
        ]
        for i, (label, color, style) in enumerate(subtitles, 1):
            sheet.merge_cells(start_row=i, start_column=1, end_row=i, end_column=len(labels))
            cell = sheet.cell(i, 1, label)
            cell.data_type = 's'
            cell.fill = PatternFill('solid', fgColor=color)
            cell.font, cell.alignment = style, left
            sheet.row_dimensions[i].height = 36 if i == 1 else 26
        widths = [17]
        for j, field in enumerate(fields, 1):
            widest = max((_text_width(line) for row in values for line in row[j].splitlines()), default=0)
            cap = 54 if field.get('is_long_text') or widest > 42 else 34
            widths.append(min(cap, max(16, _text_width(labels[j]) + 7, widest + 5)))
        for col, label in enumerate(labels, 1):
            cell = sheet.cell(3, col, label)
            cell.data_type = 's'
            cell.font, cell.alignment, cell.border = font('FFFFFF', 11, True), center, border
            cell.fill = PatternFill('solid', fgColor=accent)
            sheet.column_dimensions[get_column_letter(col)].width = widths[col - 1]
        sheet.row_dimensions[3].height = 32
        id_font = font(accent, 11, True)
        for i, row in enumerate(values, 4):
            lines = 1
            for j, value in enumerate(row, 1):
                cell = sheet.cell(i, j, value)
                if j > 1:
                    # Never let Excel interpret standard text as formulas or error codes.
                    cell.data_type = 's'
                    capacity = widths[j - 1] - 4
                    lines = max(lines, sum(max(1, (_text_width(line) + capacity - 1) // capacity)
                                           for line in value.splitlines()))
                cell.fill, cell.border = zebra[i % 2], border
                cell.font = id_font if j == 1 else body_font
                cell.alignment = center if j == 1 or widths[j - 1] <= 18 else left
            sheet.row_dimensions[i].height = min(408, 12 + 18 * lines)
        sheet.auto_filter.ref = f'A3:{get_column_letter(len(labels))}{len(rows) + 3}'
    output = BytesIO()
    book.save(output)
    book.close()
    output.seek(0)
    return output


def schema_id(version, secret):
    fields = [(f['field_key'], f['field_label']) for f in version['fields']]
    if not fields:
        raise InvalidTemplate('请先在「维护版本与字段」中配置并保存字段，再下载模板。')
    payload = ['checklist-xlsx-v1', version['inspection_table_id'], version['id'], fields]
    return hmac.new(secret.encode(), json.dumps(payload).encode(), hashlib.sha256).hexdigest()


def make_template(version, secret):
    marker = schema_id(version, secret)
    book = Workbook()
    sheet = book.active
    sheet.title = DATA_SHEET
    sheet.freeze_panes = 'A2'
    sheet.row_dimensions[1].height = 32
    sheet.sheet_properties.pageSetUpPr.fitToPage = True
    sheet.sheet_format.defaultRowHeight = 24
    sheet.sheet_properties.tabColor = '126860'
    header_fill = PatternFill('solid', fgColor='155768')
    header_font = Font(name='微软雅黑', size=11, bold=True, color='FFFFFF')
    for col, field in enumerate(version['fields'], 1):
        label = field['field_label']
        cell = sheet.cell(1, col, label)
        cell.data_type = 's'
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(vertical='center', horizontal='center', wrap_text=True)
        dim = sheet.column_dimensions[get_column_letter(col)]
        dim.width = 48 if field.get('is_long_text') or re.search('说明|依据|标准|条款|内容', label) else max(18, min(48, len(label)*2+6))
        dim.number_format = '@'
        dim.alignment = Alignment(vertical='center', wrap_text=True)
        dim.protection = Protection(locked=False)
    # Data columns are unlocked. Explicitly style the header as locked for Excel.
    sheet.protection.sheet = True
    sheet.protection.formatColumns = False
    sheet.protection.formatRows = False
    guide = book.create_sheet(GUIDE_SHEET)
    guide.sheet_view.showGridLines = False
    guide.column_dimensions['A'].width = 18
    guide.column_dimensions['B'].width = 86
    instructions = [
        ('外部规范导入', version['table_name']),
        ('目标版本', f"v{version['version_number']} · {version['version_name']}"),
        ('01  配置字段', '先在「维护版本与字段」保存字段。调整字段后请重新下载模板，不要修改、增删或移动列。'),
        ('02  填写数据', '在「规范数据」第 2 行起逐行填写，每行一条，粘贴时仅粘贴值。不要填外部规范 ID，不使用公式或合并单元格。'),
        ('03  导入检查', '保留两个工作表，上传原格式 .xlsx 文件。空行跳过，重复行需修正；每格最多 3000 字，每次最多 1000 条。'),
        ('04  确认追加', '请核对检查表、版本和预览。确认后系统自动编号，已有数据不会被覆盖，版本启用状态不变。'),
    ]
    for index, (title, text) in enumerate(instructions, 1):
        guide.row_dimensions[index].height = 44
        for col, value in enumerate((title, text), 1):
            cell = guide.cell(index, col, value)
            cell.data_type = 's'
            cell.fill = header_fill if index == 1 else PatternFill('solid', fgColor='ECF5F7' if col == 1 else 'F7FAFC')
            cell.font = header_font if index == 1 else Font(name='微软雅黑', size=11, bold=col == 1, color='173B50')
            cell.alignment = Alignment(vertical='center', wrap_text=True, indent=1)
    guide['A7'] = marker
    guide.row_dimensions[7].hidden = True
    guide.protection.sheet = True
    output = BytesIO()
    book.save(output)
    output.seek(0)
    return output


def check_archive(data):
    if not data or len(data) > MAX_UPLOAD:
        raise InvalidTemplate('请上传非空且不超过 5 MB 的 .xlsx 模板。')
    with ZipFile(BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 200 or sum(i.file_size for i in entries) > 24 * 1024 * 1024:
            raise InvalidTemplate('工作簿过大，请使用原模板分批导入，勿添加图片等附件。')
        for entry in entries:
            if entry.filename.endswith('.xml'):
                xml = archive.read(entry)
                if b'<!DOCTYPE' in xml or b'<!ENTITY' in xml:
                    raise InvalidTemplate('文件结构异常，请重新下载模板。')
                if entry.filename.startswith('xl/worksheets/') and re.search(rb'<(?:\w+:)?mergeCell\b', xml):
                    raise InvalidTemplate('模板不支持合并单元格，请取消合并后重试。')


def _value(cell, row, label):
    value = cell.value
    if value is None:
        return ''
    if cell.data_type in ('f', 'e'):
        raise InvalidTemplate(f'第 {row} 行「{label}」有公式或错误值，请改为纯文本或粘贴值。')
    if isinstance(value, (date, datetime, time)):
        value = value.isoformat()
    text = str(value).strip()
    if len(text) > 3000:
        raise InvalidTemplate(f'第 {row} 行「{label}」超过 3000 字，请缩短后重新上传。')
    return text


def _parse_rows(sheet, fields):
    labels = [f['field_label'] for f in fields]
    # Do not trust the worksheet's cached dimension: some editors leave it stale.
    sheet.reset_dimensions()
    rows = sheet.iter_rows()
    header = next(rows, ())
    for idx, expected in enumerate(labels):
        if idx >= len(header) or header[idx].data_type != 's' or header[idx].value != expected:
            raise InvalidTemplate(f'第 {get_column_letter(idx+1)} 列表头应为「{expected}」。请勿修改、增删或调整字段顺序。')
    if any(c.value is not None for c in header[len(labels):]):
        raise InvalidTemplate('表头含有未配置的字段，请勿增加列或填写外部规范 ID。')
    result = []
    seen = {}
    for number, cells in enumerate(rows, 2):
        if number > 10001:
            raise InvalidTemplate('工作表行数异常，请清理多余空行后重试。')
        if any(c.value is not None for c in cells[len(labels):]):
            raise InvalidTemplate(f'第 {number} 行在模板字段之外有数据，请删除多余内容。')
        values = tuple(_value(cells[i], number, label) if i < len(cells) else '' for i, label in enumerate(labels))
        if not any(values):
            continue
        if values in seen:
            raise InvalidTemplate(f'第 {number} 行与第 {seen[values]} 行内容重复，请保留一条。')
        seen[values] = number
        result.append((number, values))
        if len(result) > MAX_ROWS:
            raise InvalidTemplate('每次最多导入 1000 条规范，请分批上传。')
    if not result:
        raise InvalidTemplate('未找到规范数据，请在「规范数据」第 2 行起填写。')
    return result


def read_template(data, version, secret):
    expected = schema_id(version, secret)
    try:
        check_archive(data)
        book = load_workbook(BytesIO(data), read_only=True, data_only=False, keep_links=False)
        try:
            if sorted(book.sheetnames) != sorted([DATA_SHEET, GUIDE_SHEET]):
                raise InvalidTemplate('请保留原模板的「规范数据」和「填写说明」两个工作表，不要增删或重命名。')
            if book[GUIDE_SHEET]['A7'].value != expected:
                raise InvalidTemplate('检查表、版本或字段与模板不匹配，请重新下载当前版本的模板。')
            return _parse_rows(book[DATA_SHEET], version['fields'])
        finally:
            book.close()
    except InvalidTemplate:
        raise
    except Exception as exc:
        raise InvalidTemplate('无法读取该文件，请上传系统下载的 .xlsx 模板，不要加密。') from exc


def check_existing(cur, physical, version, rows):
    keys = [f['field_key'] for f in version['fields']]
    cur.execute(sql.SQL('SELECT standard_id, {} FROM {} WHERE checklist_version_id=%s').format(
        sql.SQL(', ').join(map(sql.Identifier, keys)), sql.Identifier(physical)), (version['id'],))
    candidates = {values: number for number, values in rows}
    for existing in cur:
        values = tuple(str(existing[key] or '').strip() for key in keys)
        if values in candidates:
            raise InvalidTemplate(f"第 {candidates[values]} 行与本版本已有规范 {standard_numbers.display(existing['standard_id'])} 重复，请移除该行。")


def append_rows(cur, physical, version, rows, numbers, actor_id):
    columns = ['standard_id', 'checklist_version_id', *[f['field_key'] for f in version['fields']]]
    query = sql.SQL('INSERT INTO {} ({}) VALUES %s').format(
        sql.Identifier(physical), sql.SQL(', ').join(map(sql.Identifier, columns)))
    records = [(number, version['id'], *values) for number, (_, values) in zip(numbers, rows, strict=True)]
    execute_values(cur, query, records)
    cur.execute('UPDATE inspection_tables SET updated_at=CURRENT_TIMESTAMP WHERE id=%s', (version['inspection_table_id'],))
    cur.execute('''INSERT INTO checklist_version_events(inspection_table_id,checklist_version_id,action,actor_id,detail)
        VALUES (%s,%s,%s,%s,%s)''', (version['inspection_table_id'], version['id'], 'Excel 导入规范', actor_id,
        Json({'count': len(records), 'first_id': numbers[0], 'last_id': numbers[-1], 'standard_ids': numbers})))
