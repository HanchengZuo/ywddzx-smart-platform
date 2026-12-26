"""One metric implementation for generation, drill-down, filtered views and export."""

from collections import Counter, defaultdict
from statistics import mean, correlation
from math import floor
from panorama_engine import UNABLE

FILTERS = (
    "dept",
    "dim",
    "table",
    "area",
    "station",
    "mode",
    "month",
    "nature",
    "big",
    "small",
    "status",
    "feedback",
    "timing",
    "content",
    "value",
    "theme",
    "external",
    "cause",
    "pendingReason",
    "grade",
    "group",
    "kind",
    "key",
    "reason",
    "title",
)


def ratio(n, d):
    return n / d if d else None


def avg(values):
    v = [x for x in values if x is not None]
    return mean(v) if v else None


def quartiles(values):
    a = sorted(x for x in values if x is not None)
    if not a:
        return []
    out = []
    for q in (0.25, 0.5, 0.75):
        f = (len(a) - 1) * q
        i = floor(f)
        out.append(a[i] + (f - i) * (a[min(i + 1, len(a) - 1)] - a[i]))
    return out


def density_score(x, qs, tail):
    if x is None or not qs:
        return None
    if not x:
        return 100
    x0, y0 = 0, 100
    for x1, y1 in zip([*qs, tail * qs[-1]], [90, 75, 60, 30]):
        if x1 > x0 and x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
        x0, y0 = x1, y1
    return 30


def contains(x, f):
    return all(
        str(x.get(k, "")) in [str(i) for i in (v if isinstance(v, list) else [v])]
        for k, v in f.items()
        if v not in ("", None) and k in FILTERS
    )


def group(items, key):
    out = defaultdict(list)
    for x in items:
        out[x[key]].append(x)
    return out


def distribution(items, key):
    return dict(Counter(x.get(key) or "未记录" for x in items).most_common())


def visits(records, unit):
    return len(
        {
            (
                x["station"],
                x["month"]
                if unit == "站月"
                else ("b", x["batch_id"])
                if x.get("batch_id") and x.get("batch_date")
                else ("d", x["day"]),
            )
            for x in records
        }
    )


def enrich(rows, cat, r):
    for x in rows:
        if "station" in x:
            s = cat["stations"][str(x["station"])]
            x.update(area=s["area"] or "未分区", name=s["name"])
        if x["kind"] == "issue":
            if x.get("cause") == "待确认":
                x.setdefault("pendingReason", x["basis"].split(" · ")[-1])
            path = x.get("cause", "待确认").split("/")
            x["nature"], x["big"], x["small"] = path if len(path) == 3 else ["待确认"] * 3
            x["high"] = bool(
                set(r["risk"])
                & {x["big"], x["small"], x["feedback"], x["status"], "禁止项" if x["ban"] else ""}
            )


def metrics(items, r):
    f = [x for x in items if x["mode"] == "offline" and x["kind"] == "issue"]
    v = [x for x in items if x["mode"] == "online" and x["kind"] == "issue"]
    a = [x for x in items if x["mode"] == "offline" and x["kind"] == "record"]
    b = [x for x in items if x["mode"] == "online" and x["kind"] == "record"]
    fixed = sum(x["feedback"] == "已整改" for x in f)
    unable = sum(x["feedback"] in UNABLE for x in f)
    n = len(f)
    count = visits(a, r["unit"])
    risk = sum(x["high"] for x in f)
    return dict(
        n=n,
        visits=count,
        covered=len(group(a, "station")),
        density=ratio(n, count),
        high=risk,
        video=len(v),
        videoCovered=len(group(b, "station")),
        videoVisits=visits(b, r["unit"]),
        fixed=fixed,
        unable=unable,
        rect=ratio(fixed, fixed + unable),
        feedbackRate=ratio(fixed + unable, n),
        closed=ratio(sum(x["status"] == "已闭环" for x in f), n),
        pending=sum(x["status"] == "待整改" for x in f),
        coverage=ratio(sum(x["cause"] != "待确认" for x in f), n),
        highlights=sum(x["kind"] == "highlight" for x in items),
    )


def score(stations, r):
    qs = quartiles(x["density"] for x in stations)
    for x in stations:
        n = x["n"]
        x.update(
            score=None, rank=None, grade="未评级", densityScore=density_score(x["density"], qs, r["tail"])
        )
        if not n or not x["visits"]:
            continue
        x.update(severity=max(20, 100 - 150 * x["high"] / n), rectScore=100 * (x["rect"] or 0))
        x["contributions"] = [
            x[k] * w / 100 for k, w in zip(("densityScore", "severity", "rectScore"), r["weights"])
        ]
        x["score"] = sum(x["contributions"])
    eligible = sorted(
        [x for x in stations if x["score"] is not None and x["n"] >= r["threshold"]],
        key=lambda x: (-x["score"], x["id"]),
    )
    N = len(eligible)
    mid = quartiles(x["score"] for x in eligible)
    grades = N >= r["green"] + r["red"] and N > 1
    counts = Counter(x["score"] for x in eligible)
    for i, x in enumerate(eligible):
        if i and eligible[i - 1]["score"] == x["score"]:
            x.update(rank=eligible[i - 1]["rank"], grade=eligible[i - 1]["grade"])
            continue
        grade = "蓝" if x["score"] >= mid[1] else "橙"
        if grades and i + counts[x["score"]] <= r["green"]:
            grade = "绿"
        elif grades and i >= N - r["red"]:
            grade = "红"
        x.update(rank=i + 1, grade=grade)
    return dict(quartiles=qs, median=mid[1] if mid else None, graded=grades, eligible=N)


def board(data, f=None, baseline=None):
    f = f or {}
    cat, r, months = data["catalog"], data["rules"], data["months"]
    items = [x for x in data["rows"] if x["kind"] != "summary" and not x["reason"] and contains(x, f)]
    by = group(items, "station")
    stations = []
    for s in cat["stations"].values():
        loc = dict(s, station=s["id"], area=s["area"] or "未分区")
        if not contains(loc, {k: v for k, v in f.items() if k in ("station", "area")}):
            continue
        rows = by[s["id"]]
        m = metrics(rows, r)
        state = (
            ("有现场问题" if m["n"] else "现场零问题")
            if m["visits"]
            else ("仅视频" if m["videoVisits"] else "无有效记录")
        )
        stations.append(dict(loc, **m, state=state, missing=not (s.get("latitude") and s.get("longitude"))))
    sample = score(stations, r)
    if baseline:
        index = {s["id"]: s for s in baseline["stations"]}
        for s in stations:
            s["base"] = {
                k: index[s["id"]].get(k)
                for k in (
                    "rank",
                    "score",
                    "grade",
                    "contributions",
                    "n",
                    "visits",
                    "density",
                    "high",
                    "fixed",
                    "unable",
                    "rect",
                )
            }
            s.update(rank=s["base"]["rank"], grade=s["base"]["grade"])
    field = [x for x in items if x["kind"] == "issue" and x["mode"] == "offline"]
    video = [x for x in items if x["kind"] == "issue" and x["mode"] == "online"]
    hl = [x for x in items if x["kind"] == "highlight"]
    pairs = [x for x in items if x["kind"] == "pair"]
    allm = metrics(items, r)
    areas = []
    for name, ss in group(stations, "area").items():
        areas.append(
            dict(
                area=name,
                count=len(ss),
                score=avg(s["score"] for s in ss),
                samples=sum(s["score"] is not None for s in ss),
                density=avg(s["density"] for s in ss),
                rect=avg(s["rect"] for s in ss),
                n=sum(s["n"] for s in ss),
                video=sum(s["video"] for s in ss),
                grades=distribution(ss, "grade"),
            )
        )
    repeat = Counter((x["station"], x["content"]) for x in video)
    similar = [
        dict(station=s, content=c, n=n, name=cat["stations"][str(s)]["name"])
        for (s, c), n in repeat.most_common()
        if n >= 2
    ]
    matched = [s for s in stations if s["visits"] and s["videoVisits"]]
    X = [s["n"] for s in matched]
    Y = [s["video"] for s in matched]
    corr = correlation(X, Y) if len(X) >= 3 and len(set(X)) > 1 and len(set(Y)) > 1 else None
    trend = group(items, "month")
    stubborn = []
    ids = {x["key"]: x for x in field}
    pc = Counter(ids[x["refs"][1]]["small"] for x in pairs if x["refs"][1] in ids)
    checked = {x["station"] for x in items if x["kind"] == "record" and x["mode"] == "offline"}
    for small, rows in group(field, "small").items():
        if small != "待确认":
            k = len(checked.intersection(group(rows, "station")))
            stubborn.append(
                dict(small=small, n=len(rows), sites=k, spread=ratio(k, len(checked)), pairs=pc[small])
            )
    timing = [x["duration"] for x in field if x["duration"] is not None]
    chosen = [x for x in field if x["cause"] != "待确认"]
    cohorts = {}
    for color in ("绿", "红"):
        ids = {s["id"] for s in stations if s["grade"] == color}
        cohort = [x for x in field if x["station"] in ids]
        cohorts[color] = dict(
            ids=sorted(ids),
            n=len(cohort),
            big=distribution(cohort, "big"),
            dim=distribution(cohort, "dim"),
            sites=len(ids),
        )
    summary = next((x for x in data["rows"] if x["kind"] == "summary"), {})
    return dict(
        metrics=allm,
        stations=stations,
        areas=areas,
        sample=sample,
        baseline=baseline["sample"] if baseline else sample,
        cohorts=cohorts,
        comment=None if f else summary.get("comment"),
        hypothesis=None if f else summary.get("hypothesis"),
        meanDensity=avg(x["density"] for x in stations),
        grades=distribution(stations, "grade"),
        states=distribution(stations, "state"),
        missing=sum(s["missing"] for s in stations),
        status=distribution(field, "status"),
        feedback=distribution(field, "feedback"),
        timing=distribution(field, "timing"),
        timeQ=quartiles(timing),
        nature=distribution(field, "nature"),
        big=distribution(field, "big"),
        small=distribution(field, "small"),
        dim=distribution(field, "dim"),
        human=ratio(sum(x["nature"] == "人因" for x in chosen), len(chosen)),
        trend=[dict(month=m, **metrics(trend[m], r)) if trend[m] else dict(month=m) for m in months],
        stubborn=sorted(stubborn, key=lambda x: -x["n"])[:12],
        pair=distribution(pairs, "decision"),
        videoTable=distribution(video, "title"),
        hot=dict(Counter(x["content"] for x in video).most_common(12)),
        ban=sum(x["ban"] for x in video),
        repeated=similar,
        correlation=corr,
        paired=len(X),
        marked=sum(bool(x.get("is_excellent")) for x in field),
        selected=sum(x["special"] == "选用" for x in field),
        recommended=sum(x["recommend"] for x in field),
        aiSpecial=sum(x.get("aiSpecial") == "推荐" for x in field),
        theme=distribution(hl, "theme"),
        hlDept=distribution(hl, "dept"),
        hlValue=distribution(hl, "value"),
        examples=sum(bool(x.get("example")) for x in hl),
    )


def reconcile(rows):
    counts = defaultdict(Counter)
    for x in rows:
        if x["kind"] == "summary":
            continue
        name = x["kind"] + ":" + x["mode"]
        c = counts[name]
        c["read"] += 1
        c[x["reason"] or "included"] += 1
        c["exceptions"] += int(
            bool(
                x.get("stale")
                or x.get("conflict")
                or x.get("missing_record")
                or (x["kind"] == "issue" and not x.get("description"))
            )
        )
    return counts


def coverage(standards, rows):
    totals = defaultdict(Counter)
    for x in standards.values():
        c = totals[x["table"]]
        c["total"] += 1
        c[x["group"]] += 1
        for k in ["active", "archived", "complete", "conflict", "linked"]:
            c[k] += int(x[k])
    issues = [x for x in rows if x["kind"] == "issue" and not x["reason"] and x["mode"] == "offline"]
    return dict(
        groups=totals,
        total=len(issues),
        cited=sum(bool(x.get("codes")) and not x["mismatch"] for x in issues),
        mismatch=sum(x["mismatch"] for x in issues),
        unique=sum(x["ruleCause"] != "待确认" for x in issues),
        pending=sum(x["cause"] == "待确认" for x in issues),
        reasons=Counter(x["pendingReason"] for x in issues if x["cause"] == "待确认"),
    )
