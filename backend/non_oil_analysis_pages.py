"""Fill the editable design fragments from the November report (pages 39, 50, 51)."""
from copy import deepcopy
from io import BytesIO
from math import ceil
from pathlib import Path
from zipfile import ZipFile

from pptx.oxml import parse_xml
from pptx.oxml.ns import qn
from pptx.util import Pt

from non_oil_results import CAUSES

LAYOUTS = Path(__file__).parent / 'assets/non_oil_report_template/analysis_layouts.zip'
REGIONS = ('浦东', '闵普徐', '松金', '嘉青', '南汇', '宝静', '奉贤', '崇明')
DIFFICULTY = (
    ('立即整改', '1周内', '补齐并核对价签，补货、调整陈列，清洁货架'),
    ('流程优化', '2–4周', '复盘库存，核对收货入库、过机、串号和调拨记录'),
    ('专项治理', '1–3个月', '完善仓库分区、消防管理、临期商品处置及台账'),
    ('基础规范类', '持续改进', '落实日常巡检、陈列维护和员工服务培训'),
)
CHECKS = (
    '可对照货架、价签和系统售价，核查补货与调价时是否同步更新陈列。',
    '建议逐笔核对收货、入库、销售和调拨凭证，定位实物与系统记录出现偏差的环节。',
    '建议将现场检查结果与台账逐项比对，核实异常商品的存放、处置及复查记录。',
    '建议将销售记录与审批单、收银记录逐笔核对，检查业务手续是否完整。',
)
PAIR_CHECKS = {
    (0, 1): '建议从缺货或空板商品入手，对照系统库存、收货单和货架实物核查补货情况。',
    (0, 2): '建议联查货架与仓库，核对商品分区、保质期和上架记录是否一致。',
    (0, 3): '建议对照价签、促销政策与实际结算小票，核实货架信息是否与销售执行一致。',
    (1, 2): '建议按库位复盘实物，逐笔核对出入库记录及异常商品处置台账。',
    (1, 3): '建议对照销售小票、团购单据和库存变动，核查销售与扣减库存是否同步。',
    (2, 3): '建议从销售凭证追溯至出库记录，核对经办手续和台账是否完整。',
}


def _layout(slide, name):
    # Only white-listed shapes and PNGs are in the asset; the deck supplies its own logo/layout.
    tree = slide.shapes._spTree
    for shape in list(slide.shapes):
        tree.remove(shape._element)
    for relation in list(slide.part.rels.values()):
        if relation.reltype.endswith('/image'):
            slide.part.drop_rel(relation.rId)
    with ZipFile(LAYOUTS) as bundle:
        source = parse_xml(bundle.read(name + '.xml'))
        for image in source.xpath('.//a:blip'):
            key = qn('r:embed')
            _, rid = slide.part.get_or_add_image_part(BytesIO(bundle.read(image.get(key))))
            image.set(key, rid)
        for node in list(source)[2:]:
            tree.insert_element_before(node, 'p:extLst')
    # IDs inside each source fragment are stable, including shapes in the three-card group.
    return {int(n.get('id')): n.getparent().getparent() for n in tree.xpath('.//p:cNvPr')}


def _text(shape, value, size=None):
    runs = shape.findall('.//' + qn('a:t'))
    if not runs:
        raise ValueError('非油报告版式缺少文字位置。')
    runs[0].text = str(value)
    for extra in runs[1:]:
        extra.text = ''
    if size:
        for style in shape.iter(qn('a:rPr')):
            style.set('sz', str(int(size * 100)))


def _table(shape, headers, rows, *, height, header, font, row_heights=None):
    table = shape.find('.//' + qn('a:tbl'))
    templates = table.findall(qn('a:tr'))
    for old in templates:
        table.remove(old)
    columns = table.findall('.//' + qn('a:gridCol'))
    if not rows:
        rows = [('暂无记录', *['-'] * (len(headers)-1))]
    heights = row_heights or [(height - header) / len(rows)] * len(rows)
    shape.find(qn('p:xfrm')).find(qn('a:ext')).set('cy', str(Pt(height)))
    for index, (data, h) in enumerate(zip([headers, *rows], [header, *heights], strict=True)):
        tr = deepcopy(templates[index if index < len(templates) else 1 + (index-1) % 2])
        tr.set('h', str(Pt(h)))
        for col, cell, value in zip(columns, tr.findall(qn('a:tc')), data, strict=True):
            width = int(col.get('w')) / 12700
            size = font if index else min(header * .59, int(cell.find('.//' + qn('a:rPr')).get('sz', '1100')) / 100)
            units = sum(1 if ord(ch) > 127 else .55 for ch in str(value))
            while size > 8 and ceil(units * size / (width - 5)) * size * 1.23 > h:
                size -= .5
            _text(cell, value, size)
            props = cell.find(qn('a:tcPr'))
            props.attrib.update({'marT':'0', 'marB':'0', 'marL':'25400', 'marR':'25400', 'anchor':'ctr'})
            for spacing in cell.iter(qn('a:spcPct')):
                spacing.set('val', '100000')
        table.append(tr)


def _pct(value):
    return f'{value:.1f}%' if value is not None else '-'


def inventory_pages(prs, layout, comparison):
    total, count = comparison['total'], comparison['count']
    regions = [r for r in comparison['regions'] if r['count']]
    order = {name + '片区': pos for pos, name in enumerate(REGIONS)}
    passed = sorted((s for s in comparison['stations'] if s['accurate']),
                    key=lambda s: (order.get(s['region'], len(order)), s['region'], s['station_name']))
    pages = max(1, ceil(len(passed) / 14))
    per_page = ceil(len(passed) / pages)
    for page in range(pages):
        slide = prs.slides.add_slide(layout)
        shapes = _layout(slide, 'inventory')
        suffix = f'（{page+1}/{pages}）' if pages > 1 else ''
        for key, text in {
            3: '商品抽盘准确率100%站点 · 占比对比' + suffix,
            5: '抽盘100%站点', 6: f'{count} 座', 8: '本月抽查站点', 9: f'{total} 座',
            11: '全局占比', 12: _pct(comparison['percentage']), 13: '各片区/单位抽盘100%站点占比',
            15: f'抽盘准确100%站点名单（{count}座）',
        }.items():
            _text(shapes[key], text)
        batch = passed[page*per_page:(page+1)*per_page]
        left = [(r['region'], r['count'], r['total'], _pct(r['percentage'])) for r in regions]
        right = [(s['region'], s['station_name']) for s in batch]
        if not total:
            right = [('本期无抽盘记录', '-')]
        if not count and total:
            right = [('本期无准确率100%的站点', '-')]
        if len(left) > 16:
            left = left[page*len(left)//pages:(page+1)*len(left)//pages]
        for key, titles, rows in (
            (14, ['片区/单位', '100%站数', '片区站数', '片区占比'], left),
            (16, ['所属地', '站点名称'], right),
        ):
            height = 30 + min(25 * max(len(left), len(right)), 38 * max(1, len(rows)), 285)
            _table(shapes[key], titles, rows, height=height, header=30, font=12)
        yield slide


def _findings(metrics):
    top, ranking, means = metrics['top_projects'], metrics['ranking'], metrics['means']
    concentration = '、'.join(f"{p['name']}{p['count']}项" for p in top)
    if top:
        concentration += f"，占全部问题的{_pct(metrics['combined_share'])}。"
    else:
        concentration = '本期没有纳入分析的非油现场检查问题。'
    regional = '、'.join(f"{r['unit']}{r['average']:.1f}项" for r in ranking[:3])
    regional = '站均问题数：' + regional + '。' if regional else '本期无受检站点。'
    if 'holding' in means and 'region' in means:
        regional += f"控（参）股单位站均{means['holding']:.1f}项，管理片区站均{means['region']:.1f}项。"
    repeated = '，'.join(f"{r['name']}涉及{r['stations']}座站" for r in metrics['repeated'][:3])
    return [('问题集中度', concentration), ('区域差异', regional),
            ('跨站重复问题', repeated + '。' if repeated else '本期未识别到多站重复出现的同类表现。')]


def _cards(shapes, ids, items):
    for idx, (title, body) in enumerate(ids):
        label, content = items[idx] if idx < len(items) else ('', '')
        _text(shapes[title], label, 15 if len(label) <= 12 else 13)
        _text(shapes[body], content, 13 if len(content) <= 60 else 12)


def edit_results(slide, report):
    shapes = _layout(slide, 'results')
    summary, data = report['summary'], report['result_metrics']
    count, stations = summary['total_issue_count'], summary['station_count']
    regions, holdings = summary['region_count'], summary['holding_unit_count']
    top = data['top_projects']
    _text(shapes[390], '五、检查结果分析')
    period = '本期' if summary.get('date_range_customized') else report['month_label']
    lead = f'{period}非油现场与团购检查覆盖{stations}座站、{regions}个管理片区'
    focus = '、'.join(f"{p['name']}（{_pct(p['percentage'])}）" for p in top)
    overview = f'现场检查中，{focus}合计占全部问题的{_pct(data["combined_share"])}。' if len(top) == 2 else (
        f'现场检查项目：{focus}。' if top else '本期无现场检查问题。')
    segments = [lead, '；', '问题总计：', f'{count}项', '；', '站平均问题数：',
                f"{summary['average_issue_count']:.1f}项/站", '。', overview]
    intro = shapes[2]
    intro.find('.//' + qn('a:ext')).attrib.update({'cx': str(Pt(800)), 'cy': str(Pt(48))})
    for node, value in zip(intro.iter(qn('a:t')), segments, strict=True):
        node.text = value
    body = intro.find(qn('p:txBody'))
    for p in body.findall(qn('a:p')):
        if not any(n.text for n in p.iter(qn('a:t'))):
            body.remove(p)
    last = list(body.iter(qn('a:t')))[-1].getparent()
    last.addprevious(last.makeelement(qn('a:br')))
    for style in intro.iter(qn('a:rPr')):
        if max(len(overview), len(''.join(segments[:-1]))) > 60:
            style.set('sz', '1200')
    # The source uses a Wingdings checkmark, which renders as a letter after font substitution.
    shapes[21].find('.//' + qn('a:buChar')).set('char', '•')
    _text(shapes[21], '三大核心发现：', 16)
    metrics = [('检查加油站', f'{stations} 座'), ('覆盖片区', f'{regions} 个管理片区+{holdings} 个控（参）股单位'),
               ('发现问题', f'{count} 项'), ('站均问题数', f"{summary['average_issue_count']:.1f} 项"),
               ('重点问题', f"{report['key_issue_count']} 项（{_pct(report['key_issue_percentage'])}）")]
    metrics.extend((p['name'] + '问题', f"{p['count']} 项（{_pct(p['percentage'])}）") for p in top)
    metrics.append(('问题数≥5项的站', f"{data['frequent_count']} 座（{_pct(data['frequent_share'])}）"))
    _table(shapes[5], ['核心指标', '数值'], metrics, height=196, header=22, font=12,
           row_heights=[(196-22-34)/(len(metrics)-1) if i != 1 else 34 for i in range(len(metrics))])
    rows = [(r['rank'], r['unit'], r['stations'], r['issues'], f"{r['average']:.1f}") for r in data['ranking']]
    _table(shapes[22], ['排名', '片区/单位', '站数', '问题数', '站均'], rows,
           height=20 + min(176, max(1, len(rows))*32), header=20, font=11)
    _cards(shapes, [(10,11), (14,15), (18,19)], _findings(data))


def edit_causes(slide, report):
    shapes = _layout(slide, 'causes')
    data = report['result_metrics']
    for key, value in {
        3: '五、检查结果分析——根因与关联性分析', 4: '从问题根因、整改难度和关联性三个维度深度剖析：',
        5: '一、问题根因分类', 7: '二、整改难度评估', 9: '三、问题关联性分析',
    }.items():
        _text(shapes[key], value)
    rows = [(r['name'], r['count'], _pct(r['percentage']), r['examples'] or '本期无此类问题')
            for r in data['roots']]
    _table(shapes[6], ['根因类型', '数量', '占比', '典型表现'], rows, height=193, header=35, font=10)
    _table(shapes[8], ['难度等级', '整改周期', '典型问题类型'], DIFFICULTY, height=193, header=30, font=10)
    items = [(r['title'], r['content']) for r in data['relations']]
    labels = ('陈列', '库存', '仓储台账', '销售执行')
    for pair in data['overlaps']:
        if len(items) == 3:
            break
        i, j = pair['first'], pair['second']
        items.append((f'{labels[i]}与{labels[j]}', f"有{pair['count']}座站同时出现这两类问题。{PAIR_CHECKS[i, j]}"))
    for root in sorted(data['roots'], key=lambda r: -r['count']):
        if len(items) == 3:
            break
        if root['count']:
            items.append((root['name'], f"{root['name']}共{root['count']}项。{CHECKS[CAUSES.index(root['name'])]}"))
    if not items:
        items.append(('本期检查情况', '本期没有纳入分析的问题，暂不判断问题之间的关联。'))
    if len(items) < 2:
        items.append(('跨站表现', '本期样本不足以比较不同站点的问题表现。'))
    if len(items) < 3:
        items.append(('后续复查', '建议结合后续巡检和整改记录，核对同类问题是否重复发生。'))
    _cards(shapes, [(409,410), (413,414), (417,418)], items)
