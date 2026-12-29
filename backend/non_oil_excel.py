"""Non-oil report issue list, using the saved report classifications."""
from datetime import timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from unicodedata import east_asian_width

from PIL import Image, ImageOps
import xlsxwriter


HEADERS = ('问题ID', '序号', '站点所属地', '站点名称', '检查项目', '检查内容',
           '是否重点问题', '重点问题分类', '问题描述', '问题照片')
WIDTHS = (13, 9, 18.7, 18.7, 26.4, 32.5, 17.9, 18, 62.5, 31.25)


def list_title(start, end):
    last = end - timedelta(days=1)
    if start.day == end.day == 1 and (start.year, start.month) == (last.year, last.month):
        period = f'{start.year}年{start.month}月'
    else:
        period = f'{start}至{last}'
    return period + '非油检查问题清单'


def _row_height(values):
    # Estimate wrapped CJK lines while keeping the template's photo height.
    lines = 1
    for value, width in zip(values, WIDTHS):
        capacity = int(width) - 3
        n = 0
        for line in str(value).split('\n'):
            units = sum(2 if east_asian_width(c) in 'WFA' else 1 for c in line)
            n += max(1, (units + capacity - 1) // capacity)
        lines = max(lines, n)
    return min(409, max(92, 18 * lines + 8))


def _photo(sheet, row, item, height, folder, resolve_photo, style):
    path = resolve_photo(item['issue_photo']) if item['issue_photo'] else None
    if not path or not Path(path).is_file():
        sheet.write_string(row, 9, '照片缺失' if item['issue_photo'] else '无照片', style)
        return
    target = Path(folder) / f'{row}.jpg'
    try:
        with Image.open(path) as source:
            source.draft('RGB', (960, 960))
            source.thumbnail((960, 960))
            photo = ImageOps.exif_transpose(source).convert('RGB')
            photo.save(target, 'JPEG', quality=86, dpi=(96, 96))
            w, h = photo.size
    except (OSError, ValueError, Image.DecompressionBombError):
        sheet.write_string(row, 9, '照片无法读取', style)
        return
    # Standard drawing anchors work in both Excel and WPS without DISPIMG.
    width_px, height_px = int(WIDTHS[9] * 7 + 5), int(height * 4 / 3)
    scale = min((width_px - 10) / w, (height_px - 10) / h, 1)
    sheet.write_blank(row, 9, None, style)
    sheet.insert_image(row, 9, str(target), {
        'object_position': 1, 'x_scale': scale, 'y_scale': scale,
        'x_offset': int((width_px - w * scale) / 2),
        'y_offset': int((height_px - h * scale) / 2),
        'description': f"问题 {item['issue_id']} 现场照片",
    })


def write_list(output, title, items, resolve_photo):
    options = {'use_zip64': True, 'strings_to_formulas': False, 'strings_to_urls': False}
    with TemporaryDirectory() as folder, xlsxwriter.Workbook(output, options) as book:
        sheet = book.add_worksheet('非油检查问题清单')
        base = {'font_name': '宋体', 'font_size': 11, 'border': 1, 'align': 'center',
                'valign': 'vcenter', 'text_wrap': True}
        heading = book.add_format({**base, 'bold': True, 'font_name': 'Microsoft YaHei',
                                   'font_size': 16, 'bg_color': '#8CDDFA'})
        header = book.add_format({**base, 'bold': True, 'font_color': '#0F172A', 'bg_color': '#DCEBFF'})
        center = book.add_format(base)
        left = book.add_format({**base, 'align': 'left'})
        sheet.set_zoom(90)
        sheet.freeze_panes(2, 0)
        sheet.set_landscape()
        sheet.fit_to_pages(1, 0)
        sheet.repeat_rows(0, 1)
        sheet.set_row(0, 64)
        sheet.set_row(1, 53)
        sheet.merge_range(0, 0, 0, len(HEADERS) - 1, title, heading)
        for col, (label, width) in enumerate(zip(HEADERS, WIDTHS)):
            sheet.set_column(col, col, width)
            sheet.write_string(1, col, label, header)
        sheet.autofilter(1, 0, len(items) + 1, len(HEADERS) - 1)
        for index, item in enumerate(items, 1):
            row = index + 1
            values = (item['issue_id'], index, item['region'], item['station_name'],
                      item['project'], item['source_content'], item['key_flag'],
                      item['key_category'], item['description'])
            height = _row_height(values)
            sheet.set_row(row, height)
            for col, value in enumerate(values):
                sheet.write(row, col, value, left if col in (4, 5, 8) else center)
            _photo(sheet, row, item, height, folder, resolve_photo, center)
