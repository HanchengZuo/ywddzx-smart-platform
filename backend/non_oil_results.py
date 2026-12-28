"""Evidence for the inventory comparison and the two non-oil results pages."""
import re
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from itertools import combinations

# Inventory is an observation, not necessarily a defect. It precedes defect exclusions.
_NEGATIVE = re.compile(
    r'盘[盈亏损差]|[亏盈]盘|串货|账实不[一符]|不一致|不相符|不符|对不上|未抽盘|未盘点|'
    r'(?:差异|短缺|多出|缺少|[多少])\d+(?:瓶|包|箱|件|个|条|罐)|'
    r'(?:未达|不到|不足|并非|并不是|不是|低于|不为|非)到?(?:准确率)?100(?:\.0+)?%|'
    r'(?:准确率|相符率)(?:为|仅为|:|：)?\d{1,2}(?:\.\d+)?%|有差异|存在差异|有问题|不准确|'
    r'(?:并非|不是|不能说)(?:非问题|没问题|无问题)|并非问题|(?:其他|其余|部分)(?:商品)?(?:均)?(?:无问题|准确|账实一致)')
_POSITIVE = re.compile(
    r'非问题|没(?:有)?问题|无问题|未(?:发现|见)(?:任何)?(?:问题|差异|异常)|无(?:差异|异常|误)|'
    r'(?:抽盘|盘点)(?:结果|数量)?(?:全部|均)?(?:准确|正确|相符|一致|吻合)(?!率)|'
    r'(?:账实|帐实|账物|账账|账面与实物)(?:完全|全部|均)?(?:一致|相符)|'
    r'(?:抽盘|盘点|准确率|相符率|正确率)(?:准确率|正确率)?(?:为|达|达到|:|：)?100(?:\.0+)?%|^100(?:\.0+)?%$')
CAUSES = ('商品陈列与价签管理', '库存与账实管理', '仓储、卫生与台账管理', '特殊扣分与销售制度执行')
PROJECT_SHORT = {
    '店销商品摆放情况': '店销商品摆放', '商品订单、入库、盘点等情况': '商品订单、入库、盘点',
    '员工形象及开口服务情况': '员工形象及开口服务',
}
# One issue contributes to exactly one cause, but may supply several examples.
SIGNALS = (
    ('价签管理', '价签|价格签|标价|价格.*更新'), ('货架空板', '空板|空货架'),
    ('补货不及时', '未及时补货|未补货|补货不及时'), ('商品陈列', '出样|陈列|摆放|上架'),
    ('库存盘盈盘亏', '盘盈|盘亏|盈盘|亏盘'), ('串货串号', '串货|串号|串码|串口味'),
    ('入库与收货', '入库|收货'), ('调拨借货', '调拨|借货|借调'), ('库存差异', '账实|库存差异'),
    ('仓库分区', '分区|库位|混放'), ('消防设施', '消防|灭火器'), ('保质期管理', '过期|临期|保质期'),
    ('卫生清洁', '卫生|污渍|积灰|清洁'), ('台账记录', '台账|报表|登记簿|记录表'),
    ('销售过机', '过机|收银'), ('团购审批', '团购|审批单'), ('烟酒销售', '卷烟|香烟|烟草|白酒'),
    ('员工服务', '开口服务|仪容|着装|工装'),
)


def percent(count, total):
    if not total:
        return None
    return float((Decimal(count * 100) / total).quantize(Decimal('0.1'), rounding=ROUND_HALF_UP))


def inventory_verdict(description):
    text = re.sub(r'\s+', '', str(description or '')).replace('％', '%')
    # "无盘盈盘亏" is a positive statement; "其余商品账实一致" must not mask a shortage.
    text = re.sub(r'(?:未发现|无|没有)(?:盘盈[、或和]?盘亏|盘亏[、或和]?盘盈)', '无差异', text)
    text = re.sub(r'(?:没有|未发现有|未见有)(问题|差异|异常)', r'无\1', text)
    if _NEGATIVE.search(text):
        return False
    if _POSITIVE.search(text):
        return True
    return None


def inventory_evidence(rows):
    return [dict(issue_id=row['id'], station_id=row['station_id'], station_name=row['station_name'],
                 region=(row.get('region') or '').strip() or '未设置所属地',
                 description=(row.get('description') or '').strip(),
                 accurate=inventory_verdict(row.get('description')))
            for row in rows if str(row.get('standard_id')) == '5018']


def inventory_summary(evidence, confirmations=()):
    stations = {}
    quotes = {str(item.get('ref')): item.get('quote') for item in confirmations if isinstance(item, dict)} if isinstance(confirmations, list) else {}
    for item in evidence:
        station = stations.setdefault(item['station_id'], dict(
            station_id=item['station_id'], station_name=item['station_name'], region=item['region'],
            accurate=True, records=[]))
        verdict = item['accurate']
        quote = quotes.get(str(item['issue_id']))
        verified = (verdict is None and isinstance(quote, str) and len(quote.strip()) >= 3
                    and quote in item['description'] and re.search(r'一致|准确|相符|相同|无误|吻合|相等|正确|无偏差', quote)
                    and not re.search(r'不|未|差错|有误|部分|其余|除外|仅|少量|[多缺少]\d', item['description']))
        station['accurate'] &= verdict is True or bool(verified)
        station['records'].append(dict(issue_id=item['issue_id'], accurate=bool(verified) or verdict,
                                       source='ai' if verified else 'rule', quote=quote if verified else ''))
    totals = Counter(s['region'] for s in stations.values())
    passed = [s for s in stations.values() if s['accurate']]
    counts = Counter(s['region'] for s in passed)
    regions = [dict(region=name, count=counts[name], total=total, percentage=percent(counts[name], total))
               for name, total in totals.items()]
    regions.sort(key=lambda row: (-row['count'] / row['total'], row['region']))
    return dict(total=len(stations), count=len(passed), percentage=percent(len(passed), len(stations)),
                regions=regions, stations=list(stations.values()))


def cause_index(issue):
    if '团购' in issue['table_name']:
        return 3
    project = issue['source_project']
    if project in ('其他', '未设置检查项目', '-'):
        project = issue['category_name']
    if re.search('特殊扣分|销售行为|团购|开口服务|员工形象|ETC', project):
        return 3
    if re.search('仓库|仓储|卫生|台账|报表', project):
        return 2
    if re.search('入库|订单|盘点|库存|账实|调拨', project):
        return 1
    if re.search('陈列|价签|商品摆放', project):
        return 0
    text = issue['description']
    if re.search('价签|陈列|货架|出样', text):
        return 0
    if re.search('盘[盈亏]|入库|账实|串货', text):
        return 1
    return 3 if re.search('销售|团购|过机|审批', text) else 2


def _signals(issues):
    counts = Counter()
    stations = defaultdict(set)
    for item in issues:
        for label, pattern in SIGNALS:
            if re.search(pattern, item['description']):
                counts[label] += 1
                stations[label].add(item['station_id'])
    return [(label, len(stations[label])) for label, _ in counts.most_common()]


def _rank(units):
    ordered = sorted((row for row in units if row['station_count']),
                     key=lambda row: -row['issue_count'] / row['station_count'])
    result = []
    for pos, unit in enumerate(ordered[:10], 1):
        avg = unit['average_issue_count']
        rank = result[-1]['rank'] if result and avg == result[-1]['average'] else pos
        result.append(dict(rank=rank, unit=unit['unit_name'].removesuffix('片区'),
                           stations=unit['station_count'], issues=unit['issue_count'], average=avg))
    return result


def result_metrics(report, issues):
    total = len(issues)
    station_count = report['summary']['station_count']
    units = report['units']
    project_counts = Counter(i['source_project'] for i in issues if '现场' in i['table_name'])
    top = [dict(name=PROJECT_SHORT.get(name, name.removesuffix('情况')), count=count,
                percentage=percent(count, total)) for name, count in project_counts.most_common(2)]
    frequent = sum(count >= 5 for count in Counter(i['station_id'] for i in issues).values())
    groups = [[] for _ in CAUSES]
    for item in issues:
        groups[cause_index(item)].append(item)
    roots = []
    for name, group in zip(CAUSES, groups):
        examples = [label for label, _ in _signals(group)]
        if not examples:
            examples = list(dict.fromkeys(i['source_project'] for i in group))
        roots.append(dict(name=name, count=len(group), percentage=percent(len(group), total),
                          examples='、'.join(examples[:3]), issue_ids=[i['issue_id'] for i in group]))
    means = {}
    for kind in ('region', 'holding'):
        rows = [r for r in units if r['unit_type'] == kind]
        count = sum(r['station_count'] for r in rows)
        if count:
            means[kind] = round(sum(r['issue_count'] for r in rows) / count, 1)
    # Count overlapping stations rather than multiplying the issues at each station.
    locations = [{issue['station_id'] for issue in group} for group in groups]
    overlaps = [dict(first=i, second=j, count=len(locations[i] & locations[j]))
                for i, j in combinations(range(len(groups)), 2) if locations[i] & locations[j]]
    overlaps.sort(key=lambda pair: -pair['count'])
    return dict(top_projects=top, combined_share=percent(sum(p['count'] for p in top), total),
                overlaps=overlaps,
                frequent_count=frequent, frequent_share=percent(frequent, station_count),
                ranking=_rank(units), means=means, roots=roots,
                repeated=[dict(name=label, stations=count) for label, count in _signals(issues) if count > 1])


def _supported_text(item, eligible, limit):
    if not isinstance(item, dict):
        return ''
    ids = item.get('issue_ids')
    text = item.get('content')
    if not isinstance(ids, list) or not ids or not isinstance(text, str):
        return ''
    if not all(type(n) is int and n in eligible for n in ids):
        return ''
    text = text.strip()
    if len(text) > limit or re.search(r'[\d%％\n<>]', text):
        return ''
    return text


def apply_analysis(metrics, payload):
    """Only let the model summarize cited evidence, never write metrics or ranks."""
    roots = metrics['roots']
    eligible = {n for r in roots for n in r['issue_ids']}
    examples = payload.get('cause_examples')
    for item in examples if isinstance(examples, list) else []:
        if not isinstance(item, dict):
            continue
        for root in roots:
            if item.get('name') == root['name']:
                text = _supported_text(item, root['issue_ids'], 32)
                if text:
                    root.update(examples=text, evidence_ids=item['issue_ids'])
    relations = []
    attribution = payload.get('attribution_analysis')
    for item in attribution if isinstance(attribution, list) else []:
        text = _supported_text(item, eligible, 64)
        title = item.get('title') if text else None
        if isinstance(title, str) and 0 < len(title.strip()) <= 12 and not re.search(r'[\d%％\n<>]', title):
            relations.append(dict(title=title.strip(), content=text, issue_ids=item['issue_ids']))
    metrics['relations'] = relations[:3]
