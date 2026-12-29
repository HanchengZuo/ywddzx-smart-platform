"""Shared non-oil key-issue policy. A rule is a live overlay, not an AI decision."""
import hashlib
import json
import re

import standard_numbers

DEFAULT_PRODUCTS = ('茅台', '贵州茅台', '五粮液', '软中华', '硬中华', '软中', '硬中')
ID_CATEGORIES = ('月度盘点', '商品过期', '团购问题')
META_KEY = 'non_oil_key_rules'


def defaults():
    return {'products': list(DEFAULT_PRODUCTS), 'standards': {name: [] for name in ID_CATEGORIES}}


def normalize(data):
    if not isinstance(data, dict) or not isinstance(data.get('products'), list):
        raise ValueError('请填写重点商品名称。')
    products = []
    for value in data['products']:
        if not isinstance(value, str) or not 1 <= len(value.strip()) <= 40 or not value.isprintable():
            raise ValueError('商品名称需为 1 至 40 个可显示字符。')
        if value.strip() not in products:
            products.append(value.strip())
    if not 1 <= len(products) <= 60:
        raise ValueError('请配置 1 至 60 个重点商品名称。')
    raw = data.get('standards')
    if not isinstance(raw, dict) or set(raw) != set(ID_CATEGORIES):
        raise ValueError('请提交三类外部规范 ID 配置。')
    result = defaults()
    result['products'] = products
    owners = {}
    for category in ID_CATEGORIES:
        values = raw[category]
        if not isinstance(values, list) or len(values) > 500:
            raise ValueError(f'{category}最多可设置 500 个外部规范 ID。')
        for value in values:
            decoded = standard_numbers.decode(value)
            if not re.fullmatch(r'[1-9][0-9]{0,15}', decoded) or int(decoded) > standard_numbers.MAX_KEY:
                raise ValueError(f'{category}的外部规范 ID「{str(value)[:24]}」格式不正确。')
            code = standard_numbers.display(decoded)
            if code in owners:
                if owners[code] != category:
                    raise ValueError(f'外部规范 ID {code} 不能同时用于{owners[code]}和{category}。')
                continue
            owners[code] = category
            result['standards'][category].append(code)
    return result


def product_signature(products):
    names = sorted(products)
    if names == sorted(DEFAULT_PRODUCTS):
        return ''  # existing classifications predate the configuration feature
    return hashlib.sha256(json.dumps(names, ensure_ascii=False).encode()).hexdigest()


def effective_map(rows, stored, rules):
    owners = {code: name for name, ids in rules['standards'].items() for code in ids}
    signature = product_signature(rules['products'])
    result = {}
    for row in rows:
        issue_id = int(row['id'])
        entry = stored.get(issue_id)
        code = standard_numbers.display(row.get('standard_id'))
        if entry and entry.get('classification_source') == 'manual':
            result[issue_id] = entry
        elif code in owners:
            result[issue_id] = {'classification_source': 'standard', 'effective_category': owners[code],
                                'reason': f'命中外部规范 ID {code}，按配置归入{owners[code]}。'}
        elif entry and entry.get('product_signature', '') == signature:
            result[issue_id] = entry
    return result
