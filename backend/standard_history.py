"""Permission-scoped issue retrieval for manual search and approved AI evidence."""
from collections import Counter, defaultdict
from functools import lru_cache
import math
import re
import unicodedata
from rapidfuzz import fuzz
from standard_retrieval import cached_index, tokens


def normalize_description(text):
    # Preserve punctuation, numbers and negation: '未核对' must never equal '已核对'.
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFKC', str(text or '')).lower()).strip()


def fetch_standard_history(cur, user, mode, full_standards, scope_builder, *, table_ids=None):
    scope, params = scope_builder(cur, user)
    where = list(scope)
    if table_ids is not None:
        # One internal standard can point at both onsite and video checklists.
        where.append("i.inspection_table_id = ANY(%s)")
        params = [*params, sorted(table_ids)]
    where += ["i.audit_status='approved'", "COALESCE(i.status,'') NOT IN ('已销毁','申诉中')",
              "length(trim(COALESCE(i.description,''))) >= 4"]
    column = 'internal_standard_id' if mode == 'internal' else 'standard_id'
    allowed = {str(row['standard_id']).upper() for row in full_standards}
    cur.execute(f'''SELECT i.id, i.{column} AS reference_id, i.description,
        i.station_id, i.inspection_id
      FROM issues i JOIN inspections ins ON ins.id=i.inspection_id
      JOIN stations s ON s.id=i.station_id
      WHERE {' AND '.join(where)} ORDER BY i.id''', params)
    return tuple((int(row['id']), reference, normalize_description(row['description']),
                  int(row['station_id']), int(row['inspection_id']))
                 for row in cur.fetchall() for reference in str(row['reference_id'] or '').upper().split('、')
                 if reference in allowed)


class HistoryIndex:
    def __init__(self, history):
        self.exact = defaultdict(list)
        descriptions = defaultdict(set)
        for issue_id, standard_id, description, station_id, inspection_id in history:
            self.exact[description].append((issue_id, standard_id, station_id, inspection_id))
            descriptions[description].add(standard_id)
        # Duplicate descriptions don't multiply term frequency or popularity votes.
        self.documents = sorted(descriptions)
        self.references = [descriptions[description] for description in self.documents]
        raw = [Counter(tokens(description)) for description in self.documents]
        frequency = Counter(term for terms in raw for term in terms)
        self.idf = {term: math.log((1+len(raw))/(1+count))+1 for term, count in frequency.items()}
        self.postings = defaultdict(list)
        for i, terms in enumerate(raw):
            weights = {term: (1+math.log(count))*self.idf[term] for term, count in terms.items()}
            norm = math.sqrt(sum(value*value for value in weights.values())) or 1
            for term, weight in weights.items():
                self.postings[term].append((i, weight/norm))

    def search(self, description, standards):
        query = normalize_description(description)
        current = {str(row['standard_id']).upper(): row for row in standards}
        exact = [row for row in self.exact.get(query, []) if row[1] in current]
        ids = {row[1] for row in exact}
        stations = {row[2] for row in exact}
        inspections = {row[3] for row in exact}
        fast = None
        if len(query) >= 10 and len(ids) == 1 and len(stations) >= 3 and len(inspections) >= 3:
            identifier = next(iter(ids))
            detail = current[identifier].get('detail_text') or ''
            catalog = tuple(sorted((str(row['standard_id']).upper(), str(row.get('inspection_table_name') or ''),
                                    str(row.get('detail_text') or '')) for row in standards))
            lexical = cached_index(catalog).rank(description)
            corroborated = (identifier in {catalog[i][0] for i in lexical[:5]}
                            and len(set(tokens(query)) & set(tokens(detail))) >= 3)
            # Repeated human labels alone aren't ground truth. Require independent
            # evidence in current rules too, otherwise let AI compare candidates.
            if corroborated and not re.search(r'(?:检查内容|检查项目|检查主题|检查事项)：其他(?:\n|$|对生产经营)', detail):
                fast = {'standard_id': current[identifier]['standard_id'], 'confidence': '高',
                        'reason': f'相同描述在{len(stations)}个站点的已审核记录中引用一致，请确认适用性。'}
        terms = tokens(query)
        weights = {term: (1+math.log(count))*self.idf.get(term, 1) for term, count in terms.items()}
        norm = math.sqrt(sum(weight*weight for weight in weights.values())) or 1
        scores = defaultdict(float)
        for term, weight in weights.items():
            for i, value in self.postings.get(term, ()):
                scores[i] += weight/norm*value
        best = defaultdict(float)
        for i in sorted(scores, key=lambda i: (-scores[i], i))[:40]:
            if scores[i] < .18:
                continue
            for identifier in self.references[i]:
                if identifier in current:
                    best[identifier] = max(best[identifier], scores[i])
        # Conflicting exact references stay together as candidates, never auto-picked.
        for identifier in ids:
            best[identifier] = 1.0
        ranked = sorted(best, key=lambda identifier: (-best[identifier], identifier))[:24]
        return {'ranked_ids': [str(current[key]['standard_id']) for key in ranked], 'fast_recommendation': fast,
                'similarities': {str(current[key]['standard_id']): best[key] for key in ranked},
                'exact_count': len(exact), 'exact_conflict': len(ids) > 1,
                'top_similarity': round(max(best.values(), default=0), 4),
                'history_count': sum(len(rows) for rows in self.exact.values())}


@lru_cache(maxsize=2)
def cached_history_index(history):
    return HistoryIndex(history)


def match_history(description, standards, history):
    # Entire scoped row content is the key: edits, audit reversals and permission
    # changes cannot leave an old recommendation active until a TTL expires.
    return cached_history_index(tuple(sorted(history))).search(description, standards)


def fetch_manual_history(cur, user, scope_builder, checklist_mode):
    """Search visible issues, not just the approved evidence used by AI."""
    scope, params = scope_builder(cur, user)
    where = [*scope, "i.status IS DISTINCT FROM '已销毁'", "btrim(i.description) <> ''"]
    if checklist_mode is not None:
        # Match the inspection type, not the current activation state of its checklist.
        where.append('t.checklist_mode = %s')
        params = [*params, checklist_mode]
    cur.execute(f"""
        SELECT i.id, i.standard_id, i.internal_standard_id, i.inspection_table_id, i.description
          FROM issues i JOIN inspections ins ON ins.id=i.inspection_id
          JOIN stations s ON s.id=i.station_id
          JOIN inspection_tables t ON t.id=i.inspection_table_id
         WHERE {' AND '.join(where)}
    """, params)
    return cur.fetchall()


def _comparison_text(text):
    # Ignore copy/paste layout and trailing punctuation, but keep numbers, units and negations.
    normalized = normalize_description(text)
    return re.sub(r'[\s\u200b\ufeff,，。;；、!?！？]+', '', normalized).rstrip('.')


def _manual_similarity(query, terms, text):
    if not text:
        return 0
    if text == query:
        return 1.0
    shorter = min(len(text), len(query))
    if len(query) < 4:
        return .75 if len(query) >= 2 and query in text else 0
    if shorter < 4:
        return 0
    ratio = fuzz.ratio(query, text) / 100
    if query in text or text in query:
        return .72 + .27 * shorter / max(len(text), len(query))
    # Adjacent Chinese characters preserve local phrases when clauses change order.
    grams = set(tokens(text))
    common = len(terms & grams)
    if not common and ratio < .8:
        return 0
    dice = 2 * common / max(1, len(terms) + len(grams))
    return min(.99, max(.82 * ratio + .18 * dice, .85 * dice + .15 * ratio))


def recommend_from_history(description, standards, history, mode='external'):
    """Rank the matching issues first, then resolve each reference against the current catalog."""
    query = _comparison_text(description)
    terms = set(tokens(query))
    references = defaultdict(set)
    for item in standards:
        code = str(item['standard_id'])
        if mode == 'internal':
            for link in item['linked_externals']:
                references[str(link['external_standard_id'])].add(code)
        else:
            references[code].add(code)

    scores = {}
    matches = []
    for row in history:
        text = _comparison_text(row['description'])
        if text not in scores:
            scores[text] = _manual_similarity(query, terms, text)
        if scores[text] >= .55:
            matches.append((scores[text], row))
    matches.sort(key=lambda pair: (-pair[0], -pair[1]['id']))

    selected, unavailable = {}, {}
    for score, row in matches:
        external = str(row['standard_id'] or '')
        codes = references.get(external, set())
        if mode == 'internal':
            # Older issues often lack a snapshot. Never trust a reused CS code without a live link.
            saved = set(str(row['internal_standard_id'] or '').upper().split('、'))
            codes = (saved & codes) or codes
        evidence = {
            'issue_id': row['id'], 'external_id': external,
            'description': row['description'][:180], 'similarity': round(score * 100),
            'exact': score == 1,
        }
        if not codes and len(unavailable) < 3:
            unavailable.setdefault(external, evidence)
        for code in sorted(codes):
            if len(selected) == 6:
                break
            selected.setdefault(code, {
                'standard_id': code, 'confidence': '高' if score >= .8 else '中',
                'match': evidence,
            })
        if len(selected) == 6 and len(unavailable) == 3:
            break
    message = '已按描述相似度排序，请核对后选择。' if selected else (
        '匹配的历史规范当前不可引用，请另选适用规范。' if unavailable else
        '当前巡检类型下暂无相似问题，请核对登记模式或调整描述。')
    return {
        'generated': False, 'recommendation_source': 'local_history',
        'recommendations': list(selected.values()), 'no_related': not selected,
        'unavailable': list(unavailable.values()), 'message': message,
    }
