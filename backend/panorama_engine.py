"""Deterministic classification, evidence preparation and scoped draft overrides."""

from collections import defaultdict
from datetime import date, datetime
from itertools import combinations
import re
from panorama_data import digest, table_key

ALGORITHM = "16.9-r5"
CAUSES = {
    "人因/培训与能力不足": "政策制度不熟悉 专业知识技能不足 资质持证不符合要求 培训组织不到位",
    "人因/管理监督缺失": "台账记录管理缺失 审批审核流程不规范 监督检查不到位 整改落实不力 资金票据管理不规范 现场秩序管理不到位",
    "人因/人员操作行为不规范": "未按操作规程执行 现场维护清理不到位 服务规范执行不到位 违规操作 安全防护措施未落实",
    "物因/安装配置不规范": "电气接地跨接不规范 标识标牌缺失或不规范 防爆封堵缺失 设备配置数量不足 安装位置方式不规范",
    "物因/维护保养不到位": "锈蚀老化 清洁保养缺失 存储环境不良 日常维护补充不及时",
    "物因/设备设施缺陷": "部件损坏故障 渗漏破损 计量数据异常",
}
SCENES = dict(cause="复杂归因", special="特殊问题", pair="复发复判", highlight="亮点评价", summary="管理研判")
DEFAULT = dict(
    unit="站月",
    weights=[45, 25, 30],
    threshold=10,
    green=40,
    red=10,
    days=30,
    similarity=0.5,
    risk=["设备设施缺陷", "维护保养不到位", "站级无法整改"],
    paths=[k + "/" + x for k, v in CAUSES.items() for x in v.split()],
    tags={},
    mapping={},
    routes={},
    ai=[],
    ban=["禁止项"],
    tail=2,
)
PAIRS = ["待确认", "持续未解决", "整改后再发", "不同设备同类", "排除", "依据不足"]
TYPES = ["具体做法", "影像留痕", "待确认"]
SPECIAL = ["选用", "不选用", "待确认"]
UNABLE = ("站级无法整改", "站经无法整改", "无法整改")
ALLOWED = dict(
    issue=["description", "exclude", "cause", "special", "comment", "feedback"],
    record=["exclude"],
    highlight=["description", "exclude", "theme", "value", "example", "comment"],
    pair=["decision", "comment"],
    summary=["comment", "evidence"],
)


def validate(r):
    valid = (
        r.keys() == DEFAULT.keys()
        and r["unit"] in ("站月", "批次")
        and len(r["weights"]) == 3
        and all(type(x) is int and x >= 0 for x in r["weights"])
        and sum(r["weights"]) == 100
        and all(type(r[k]) is int and 0 <= r[k] <= 100000 for k in ["threshold", "green", "red", "days"])
        and min(r["days"], r["threshold"]) > 0
        and 0 < r["similarity"] <= 1
        and 1 < r["tail"] <= 10
        and all(
            isinstance(r[k], list) and all(isinstance(x, str) and 0 < len(x) <= 90 for x in r[k])
            for k in ["risk", "ban", "paths", "ai"]
        )
        and all(isinstance(r[k], dict) for k in ["routes", "tags", "mapping"])
        and all(
            isinstance(v, list) and len(v) == 2 and all(isinstance(x, str) and 0 < len(x) <= 60 for x in v)
            for v in r["routes"].values()
        )
        and all(re.fullmatch(r"[人物]因/[^/]+/[^/]+", x) for x in r["paths"])
        and all(x in r["paths"] for x in r["mapping"].values())
        and all(isinstance(v, str) and 0 < len(v) < 60 and "/" not in v for v in r["tags"].values())
        and r["paths"]
        and len(set(r["paths"])) == len(r["paths"])
        and set(r["ai"]) <= SCENES.keys()
    )
    if not valid:
        raise ValueError("检查权重（合计 100）、门槛、分类路径、归口或 AI 场景。")


def validate_edit(row, values, rules):
    if not values.keys() <= set(ALLOWED[row["kind"]]):
        raise ValueError("仅可调整画像分析字段。")
    for key, v in values.items():
        if key in ("exclude", "example"):
            if type(v) is not bool:
                raise ValueError("请选择是或否。")
            continue
        if not isinstance(v, str) or not v.strip() or len(v) > 2000:
            raise ValueError("请提供有效调整内容。")
        allowed = dict(
            cause=rules["paths"] + ["待确认"],
            special=SPECIAL,
            decision=PAIRS,
            feedback=["已整改", "站级无法整改", "未反馈"],
            value=TYPES,
        )
        if key in allowed and v not in allowed[key]:
            raise ValueError("选项不在当前字典中。")
        if key == "cause" and row["mode"] != "offline":
            raise ValueError("视频不纳入现场归因。")


def route(name):
    for key, dim, dept in [
        ("计量", "计量质量", "质量健康安全环保部"),
        ("设备设施", "设备设施", "发展计划部"),
        ("无异味", "环境无异味", "质量健康安全环保部"),
        ("非油", "非油业务", "非油事业部"),
        ("财务", "财务合规", "财务部"),
        ("现场检查明细", "现场运营与服务", "油气事业部"),
        ("安全", "安全环保", "质量健康安全环保部"),
    ]:
        if key in name:
            return [dim, dept]
    return ["未匹配", "未匹配"]


def reference(tables, tid, ver, rules):
    k = table_key(tid, ver)
    t = tables.get(k, tables[str(tid)])
    dim, dept = rules["routes"].get(k, rules["routes"].get(str(tid), route(t["name"])))
    return dict(
        table=k,
        title=t["name"] + " · " + ("v" + str(t["version_number"]) if t.get("version_number") else "版本未知"),
        mode=t["mode"],
        dim=dim,
        dept=dept,
    )


def classify(std, rules):
    paths = []
    for c in std["candidates"]:
        groups = defaultdict(set)
        for t in c["tags"]:
            groups[t["group_name"]].add(rules["tags"].get(str(t["id"]), t["tag_name"]))
        items = [groups[f"归因{x}级分类"] for x in "一二三"]
        path = ""
        if all(len(i) == 1 for i in items):
            a, b, d = [next(iter(x)) for x in items]
            path = "/".join([a.removesuffix("因") + "因", b, d])
        c["path"] = path
        c["valid"] = c["active"] and std["active"]
        if c["valid"]:
            paths.append(path)
    n = len(paths)
    std.update(
        count=n,
        group=["零候选", "唯一候选", "多候选"][min(2, n)],
        linked=bool(std["candidates"]),
        archived=bool(std["candidates"]) and not any(c["active"] for c in std["candidates"]),
        complete=bool(n) and all(x in rules["paths"] for x in paths),
        conflict=len(set(paths)) > 1,
        key="s" + str(std["id"]),
        kind="standard",
    )
    return std


# A checklist may combine several faults ("锈蚀或未拧紧"). Its wording alone
# cannot establish which physical defect was actually observed.
DEFECTS = {
    "锈蚀老化": (r"锈|腐蚀|老化|氧化|风化|腐烂", r"锈蚀|生锈|腐蚀|老化"),
    "防爆封堵缺失": (r"封|堵|防爆|隔爆|孔洞|填料", r"未.{0,4}封堵|封堵.{0,3}(缺失|脱落|不严)|封堵泥脱落"),
    "电气接地跨接不规范": (r"接地|跨接|静电|断接|接线|地线|地排|防雷|导线|搭接|扁铁|等电位|铜鼻|一点多接", r"未跨接|未接地|一点多接|接地线断"),
    "渗漏破损": (r"渗|漏|破|损|裂|洞|脱落|脱皮|剥落|开胶|起皮|掉漆|起泡", r"渗水|渗油|渗漏|破损|裂缝|龟裂"),
    "部件损坏故障": (None, r"故障|损坏|失灵|不亮|无法启动|无法开启"),
}


def unsupported(path, description):
    pattern = DEFECTS.get(path.split("/")[-1], (None, None))[0]
    return bool(pattern and not re.search(pattern, description or ""))


def catch_all(std):
    labels = {"检查主题", "检查内容", "检查项", "检查项目", "检查事项", "评分项", "评价条款", "内容", "检查评比标准"}
    values = {str(f["value"] or "").strip() for f in std.get("fields", []) if f["label"] in labels}
    values -= {"", "/", "-", "—"}
    return bool(values) and values <= {"其他", "其它", "非检查表类问题", "其他对生产经营有影响的问题隐患"}


def cause_basis(row, std, r):
    codes = list(dict.fromkeys(x.strip() for x in (row.get("codes") or "").split("、") if x.strip()))
    candidates = [x for x in std.get("candidates", []) if x["valid"]]
    match = std.get("tid") == row["tid"] and std.get("version") == row["checklist_version_id"]
    selected = [c for c in candidates if not codes or c["code"] in codes]
    mismatch = bool(codes and (len(selected) != len(codes) or not match))
    snapshot = row.get("internal_standard_detail_text") or ""
    changed = bool(snapshot and any(c["content"] not in snapshot for c in selected))
    # A retired checklist may be used as historical evidence for its own issues.
    # Never promote archived links to active candidates or infer registration intent.
    historical = not codes and match and not std.get("active") and bool(std.get("candidates"))
    if historical:
        selected = std["candidates"]
    paths = sorted({c["path"] for c in selected if c["path"] in r["paths"]})
    source = "登记引用" if codes else "外部规范补配"
    if historical:
        source = "历史版本补配（封存关系，仅分析）"
    reason = ""
    mapping = r["mapping"].get(str(row.get("external")))
    generic = not codes and match and catch_all(std)
    if mismatch or changed:
        reason = "历史编码或正文失配"
    elif not match:
        reason = "缺少匹配的规范版本"
    elif not selected:
        reason = "无有效候选"
    elif mapping:
        return dict(cause=mapping, basis="规范映射", mismatch=False, options=paths, conflict=False)
    elif generic:
        reason = "其他类规范，依据问题原文判断"
    elif not all(x["path"] in paths for x in selected):
        reason = "标签不完整或不属于问题字典"
    elif len(paths) != 1:
        reason = "候选归因冲突"
    elif not (row.get("description") or "").strip() or paths[0].endswith("/其他"):
        reason = "描述或证据不足"
    elif unsupported(paths[0], row["description"]):
        reason = "原文未证实该具体缺陷"
    if generic:
        extra = [p for p in r["paths"] if p not in paths]
    elif reason and paths and not codes and match and not mapping:
        # Supplemental options are suggestions for review, never registry links.
        extra = [
            p for p in r["paths"]
            if p.startswith("物因/") and p not in paths and p.split("/")[-1] in DEFECTS
            and re.search(DEFECTS[p.split("/")[-1]][1], row.get("description") or "")
        ]
    else:
        extra = []
    return dict(
        cause="待确认" if reason else paths[0],
        basis=source + (" · " + reason if reason else ""),
        mismatch=mismatch,
        options=paths + extra,
        supplemental=extra,
        generic=generic,
        conflict=changed or mismatch or len(paths) > 1,
    )


def enrich_issue(row, std, rules, values, memo):
    fields = {x["label"]: str(x["value"] or "") for x in std.get("fields", [])}
    row["content"] = next(
        (
            fields[k]
            for k in ["检查内容", "评分项", "内容", "评价条款", "稽核内容", "关键环节"]
            if fields.get(k)
        ),
        "规范 " + str(row["external"]) if row.get("external") else "未匹配",
    )
    explicit = fields.get("是否禁止项", "").strip()
    row["ban"] = (
        explicit in ("是", "1", "禁止项", "Y", "true", "True")
        if explicit
        else any(
            b in v and not v.startswith(("非禁止", "不属于禁止"))
            for b in rules["ban"]
            for v in fields.values()
        )
    )
    row["banSource"] = (
        "是否禁止项：" + explicit if explicit else "规范字段关键词" if fields else "缺少可核验规范"
    )
    row["feedback"] = values.get("feedback") or (
        "站级无法整改" if row["rectification_result"] in UNABLE else row["rectification_result"] or "未反馈"
    )
    row["special"] = values.get("special", "待确认")
    row["recommend"] = row["ban"] or row["feedback"] == "站级无法整改"
    events = row.get("events", [])
    row["firstFeedback"] = next(
        (e["created_at"] for e in events if e["action_type"] == "rectification_submitted"), None
    )
    row["closedAt"] = next((e["created_at"] for e in reversed(events) if e["to_status"] == "已闭环"), None)
    row["duration"] = None
    row["timing"] = "缺少时间"
    if row.get("rectification_at") and row.get("created_at"):
        d = (
            datetime.fromisoformat(row["rectification_at"]) - datetime.fromisoformat(row["created_at"])
        ).total_seconds() / 86400
        row["timing"] = (
            next(
                (
                    v
                    for n, v in [(3, "≤3天"), (7, "4–7天"), (14, "8–14天"), (30, "15–30天"), (60, "31–60天")]
                    if d <= n
                ),
                ">60天",
            )
            if d >= 0
            else "负时长"
        )
        row["duration"] = d if d >= 0 else None
    if row["mode"] == "offline":
        dep = [
            row.get(k)
            for k in (
                "id",
                "external",
                "tid",
                "checklist_version_id",
                "codes",
                "internal_standard_detail_text",
                "description",
            )
        ]
        options = [
            (x["code"], x["path"], x["content"], x["valid"], x["path"] in rules["paths"])
            for x in std.get("candidates", [])
        ]
        row.update(
            memo(
                "cause",
                [dep, options, std.get("version"), std.get("tid"), std.get("active"), rules["paths"],
                 catch_all(std), rules["mapping"].get(str(row["external"]))],
                lambda: cause_basis(row, std, rules),
                row,
            )
        )
        row["ruleCause"] = row["cause"]
        if "cause" in values:
            row.update(cause=values["cause"], basis="人工修订")


def clean(t):
    return re.sub(r"[\W_]+", "", (t or "").lower())


def similarity(a, b):
    a, b = clean(a), clean(b)
    if not a or not b:
        return None
    bits = defaultdict(int)
    for j, ch in enumerate(a):
        bits[ch] |= 1 << j
    # Each set bit marks an increment in the current LCS dynamic programming row.
    state = 0
    for ch in b:
        x = state | bits[ch]
        state = x & ~(x - ((state << 1) | 1))
    return 2 * state.bit_count() / (len(a) + len(b))


def apply_edit(row, edits, rules, revision):
    row["revision"] = digest(revision)
    change = edits.get(row["key"])
    if not change:
        return {}
    row["change"] = change
    if change["revision"] != row["revision"] or (
        change["values"].get("cause") not in (None, "待确认", *rules["paths"])
    ):
        row["stale"] = True
        return {}
    row.update(change["values"])
    row["manual"] = True
    return change["values"]


def prepare(raw, catalogs, rules, edits, memo, reused=None):
    standards = catalogs["standards"]
    rows = []
    groups = defaultdict(list)
    for x in raw:
        if reused and x["key"] in reused:
            row = reused[x["key"]]
            rows.append(row)
            if row["kind"] == "issue" and not row["reason"] and row["mode"] == "offline" and row["external"]:
                groups[(row["station"], row["external"], row["tid"], row["checklist_version_id"])].append(row)
            continue
        row = dict(x, **reference(catalogs["tables"], x["tid"], x["checklist_version_id"], rules))
        kind = x["kind"]
        std = standards.get(str(x.get("external")), {})
        if std and std["tid"] != x["tid"]:
            std = {}
        row["raw"] = x
        # A later feedback or review does not invalidate a confirmed semantic class.
        revision = [x, std]
        prior = edits.get(row["key"], {}).get("values", {})
        if kind == "issue" and prior.keys() <= {"cause", "description"}:
            revision = [
                {
                    k: v
                    for k, v in x.items()
                    if k
                    not in (
                        "events",
                        "status",
                        "sign_status",
                        "station_manager_signed_at",
                        "rectification_result",
                        "rectification_note",
                        "rectification_at",
                        "review_at",
                        "review_result",
                        "review_note",
                    )
                },
                std,
            ]
        values = apply_edit(row, edits, rules, revision)
        row["fullRevision"] = digest([x, std])
        reason = ""
        if kind != "record" and x["audit_status"] != "approved":
            reason = "审核否决" if x["audit_status"] == "rejected" else "待审核"
        elif x.get("status") == "已销毁":
            reason = "已销毁"
        elif row["mode"] == "online" and kind != "highlight" and x["confirmation"] != "已确认完成":
            reason = "视频未确认"
        elif row.get("exclude"):
            reason = "人工排除"
        row["reason"] = reason
        if kind == "issue":
            enrich_issue(row, std, rules, values, memo)
            if not reason and row["mode"] == "offline" and x.get("external"):
                groups[(x["station"], x["external"], x["tid"], x["checklist_version_id"])].append(row)
        if kind == "highlight":
            row.setdefault("theme", row["dim"])
            row.setdefault(
                "value",
                "影像留痕" if x.get("photo") and not (row.get("description") or "").strip() else "待确认",
            )
        rows.append(row)
    for group in groups.values():
        for a, b in combinations(sorted(group, key=lambda x: (x["day"], x["id"])), 2):
            days = (date.fromisoformat(b["day"]) - date.fromisoformat(a["day"])).days
            if days < rules["days"]:
                continue
            keys = [a["key"], b["key"]]
            texts = [a["description"], b["description"]]
            row = {
                k: b[k]
                for k in (
                    "station",
                    "tid",
                    "table",
                    "title",
                    "mode",
                    "day",
                    "month",
                    "dept",
                    "dim",
                    "external",
                )
            }
            row.update(
                key="p" + ":".join(keys), kind="pair", refs=keys, days=days, decision="待确认", reason=""
            )
            sim = memo("pair", [keys, texts], lambda: similarity(*texts), row)
            row.update(sim=sim, candidate=sim is not None and sim >= rules["similarity"])
            if not row["candidate"]:
                row["reason"] = "空描述" if sim is None else "低于阈值"
            values = apply_edit(row, edits, rules, [a["fullRevision"], b["fullRevision"], texts, sim])
            if "decision" in values:
                row["reason"] = "人工排除" if row["decision"] == "排除" else ""
            rows.append(row)
    return rows
