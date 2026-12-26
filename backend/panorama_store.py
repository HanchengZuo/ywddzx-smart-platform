"""Immutable input capture, multi-worker deduplication and staged computation."""

from collections import Counter, defaultdict
from contextlib import contextmanager
from datetime import datetime
from copy import deepcopy
import logging

from psycopg2.extras import execute_values

import panorama_ai as ai
import panorama_batch
from panorama_data import access, catalogs, directory, digest, dump, query, TZ
from panorama_engine import ALGORITHM, DEFAULT, classify, prepare, apply_edit, reference
from panorama_stats import board, enrich, reconcile, coverage


@contextmanager
def db(core):
    conn = core.get_db_connection()
    try:
        with conn, conn.cursor() as cur:
            yield cur
    finally:
        conn.close()


def draft(cur, scope):
    cur.execute("SELECT * FROM panorama_drafts WHERE scope=%s", (scope,))
    return cur.fetchone() or dict(rev=0, body=dict(rules=DEFAULT, edits={}))


def delta(old, new):
    return dict(
        added=len(new.keys() - old.keys()),
        removed=len(old.keys() - new.keys()),
        modified=sum(old[k] != new[k] for k in new.keys() & old.keys()),
    )


def capture(core, cur, a, months, body, rev):
    raw = directory(cur, a, months)
    cat = catalogs(core, cur, a)
    rules = body["rules"]
    by = defaultdict(list)
    for x in raw:
        by[x["month"]].append(x)
    for s in cat["standards"].values():
        classify(s, rules)
        s.update(reference(cat["tables"], s["tid"], s["version"], rules))
    manifests = {}
    keys = {x["key"] for x in raw}
    combo = "m" + ",".join(months)
    edits = {
        k: v
        for k, v in body["edits"].items()
        if k in keys or k == combo or (k.startswith("p") and set(k[1:].split(":")) <= keys)
    }
    used = {str(x.get("external")) for x in raw}
    related = {k: v for k, v in cat["standards"].items() if k in used}
    for m in months:
        manifests[m] = {
            x["key"]: digest(
                [
                    x,
                    reference(cat["tables"], x["tid"], x["checklist_version_id"], rules),
                    related.get(str(x.get("external"))),
                    edits.get(x["key"], {}).get("values"),
                ]
            )
            for x in by[m]
        }
    hashes = {}
    for m, manifest in manifests.items():
        used_here = {str(x.get("external")) for x in by[m] if x["kind"] == "issue"}
        hashes[m] = digest(
            [
                ALGORITHM,
                manifest,
                {k: rules["mapping"][k] for k in used_here if k in rules["mapping"]},
                rules["ban"] if used_here else [],
                {k: edits[k]["revision"] for k in manifest if k in edits},
            ]
        )
    models = ai.models(rules["ai"])
    effective = {k: v for k, v in rules.items() if k not in ("routes", "mapping", "tags")}
    effective["mapping"] = {k: v for k, v in rules["mapping"].items() if k in related}
    signature = digest(
        [
            ALGORITHM,
            hashes,
            effective,
            models,
            cat["stations"],
            {k: [v["values"], v["revision"]] for k, v in edits.items()},
        ]
    )
    info = query(
        cur,
        """SELECT DISTINCT ON(month) month,manifest,fingerprint,origin FROM panorama_months m
        JOIN panorama_runs r ON r.id=m.origin WHERE m.scope=%s AND month=ANY(%s) AND r.state IN ('ready','partial')
        ORDER BY month,(fingerprint=ANY(%s)) DESC,origin DESC""",
        (a["scope"], months, list(hashes.values())),
    )
    recent = {m["month"]: m for m in info}
    diffs = {}
    for m in months:
        prev = recent.get(m, {})
        diffs[m] = dict(
            **delta(prev.get("manifest", {}), manifests[m]),
            origin=prev.get("origin"),
            reuse=hashes[m] == prev.get("fingerprint"),
            count=len(by[m]),
        )
    return dict(
        scope=a["scope"],
        months=months,
        signature=signature,
        actor=a["actor"],
        inputs=dict(
            raw=raw,
            catalog=cat,
            rules=rules,
            models=models,
            edits=edits,
            rev=rev,
            hashes=hashes,
            manifests=manifests,
            diffs=diffs,
            at=datetime.now(TZ).isoformat(timespec="seconds"),
            algorithm=ALGORITHM,
            combo=combo,
        ),
    )


def current(cur, run):
    cur.execute(
        """SELECT id,state,created_at,progress FROM panorama_runs WHERE scope=%s AND signature=%s
                 AND state IN ('running','ready','partial') ORDER BY id DESC LIMIT 1""",
        (run["scope"], run["signature"]),
    )
    return cur.fetchone()


def find(cur, a, id):
    cur.execute("SELECT * FROM panorama_runs WHERE scope=%s AND id=%s", (a["scope"], int(id)))
    result = cur.fetchone()
    if not result:
        raise PermissionError()
    return result


def materialize(run):
    return {
        **run["result"],
        **{k: run["inputs"][k] for k in ("rules", "catalog", "at", "rev", "models", "diffs", "algorithm")},
        "months": run["months"],
        "id": run.get("id"),
        "state": run.get("state", "preview"),
    }


def start(cur, run, paid=False, force=None):
    cur.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s,0))", (run["scope"] + run["signature"],))
    existing = current(cur, run)
    if existing and (
        existing["state"] == "running"
        or not force
        and (not paid or not existing["progress"].get("remaining"))
    ):
        return existing["id"], False
    inp = run["inputs"]
    inp.update(paid=paid, force=force)
    cur.execute(
        """INSERT INTO panorama_runs(scope,months,signature,actor,state,inputs)
        VALUES(%s,%s,%s,%s,'running',%s) RETURNING id""",
        (run["scope"], run["months"], run["signature"], run["actor"], dump(inp)),
    )
    return cur.fetchone()["id"], True


def guard(core, cur, run):
    flags = ["generate"]
    if run["inputs"]["paid"]:
        flags.extend(["ai", "detail"])
    if run["inputs"]["force"]:
        flags.append("force")
    if access(core, cur, run["actor"], *flags)["scope"] != run["scope"]:
        raise PermissionError()
    cur.execute("SELECT state FROM panorama_runs WHERE id=%s", (run["id"],))
    if cur.fetchone()["state"] != "running":
        raise PermissionError()


def calculate(core, cur, run, preview=False):
    inp = run["inputs"]
    scope, origin = run["scope"], run.get("id")
    rules, cat = inp["rules"], inp["catalog"]
    paid = not preview and inp.get("paid")
    force = inp.get("force")
    counters = Counter()
    stages = defaultdict(Counter)
    tasks = []
    pending = []
    # Fetch lightweight fingerprints once per calculation, then look up only selected AI evidence.
    cache = {
        (x["stage"], x["fingerprint"]): x
        for x in query(
            cur,
            """SELECT stage,fingerprint,origin,CASE WHEN stage<>'ai' THEN data END AS data
           FROM panorama_cache WHERE scope=%s""",
            (scope,),
        )
    }

    def memo(stage, dep, fn, row):
        fp = digest([ALGORITHM, dep])
        hit = cache.get((stage, fp))
        row["reuse"] = hit["origin"] if hit else None
        stages[stage]["reuse" if hit else "new"] += 1
        if hit:
            return hit["data"]
        result = fn()
        if not preview:
            pending.append((scope, stage, fp, origin, dump(result)))
        return result

    reused = {}
    if any(x["reuse"] for x in inp["diffs"].values()):
        for m in query(
            cur,
            """SELECT month,origin,evidence FROM panorama_months
            WHERE scope=%s AND month=ANY(%s) AND fingerprint=ANY(%s)""",
            (scope, run["months"], list(inp["hashes"].values())),
        ):
            for row in m["evidence"]:
                if "revision" not in row:
                    continue
                if row.get("change"):
                    row["change"] = inp["edits"][row["key"]]
                row["reuse"] = m["origin"]
                reused[row["key"]] = row
                if row.get("ruleCause"):
                    stages["cause"]["reuse"] += 1
    rows = prepare(inp["raw"], cat, rules, inp["edits"], memo, reused)
    index = {x["key"]: x for x in rows}
    if not preview:
        guard(core, cur, run)
        # Keep the monthly base before combining months or applying model results.
        by = defaultdict(list)
        for row in rows:
            if row["kind"] != "pair" and not inp["diffs"][row["month"]]["reuse"]:
                by[row["month"]].append(deepcopy(row))
        run["monthly"] = by
        if pending:
            execute_values(
                cur,
                """INSERT INTO panorama_cache(scope,stage,fingerprint,origin,data) VALUES %s
                ON CONFLICT DO NOTHING""",
                sorted(pending),
                page_size=500,
            )
        cur.connection.commit()

    def analyze(batch, facts=None):
        specs = []
        for x in batch:
            for scene in ai.candidates(x):
                if scene in rules["ai"]:
                    spec = ai.request_spec(
                        scene, x, index, dict(rules=rules, catalog=cat, models=inp["models"]), facts
                    )
                    specs.append((x, scene, spec, digest(spec)))
        hits = (
            {
                v["fingerprint"]: v
                for v in query(
                    cur,
                    """SELECT fingerprint,origin,data FROM panorama_cache
            WHERE scope=%s AND stage='ai' AND fingerprint=ANY(%s)""",
                    (scope, [fp for _, _, _, fp in specs if ("ai", fp) in cache]),
                )
            }
            if specs
            else {}
        )
        if not preview:
            cur.connection.commit()
        batched = {}
        missing = [x for x in specs if x[3] not in hits]
        if paid and not force and len(missing) >= 8:

            def process(group):
                with db(core) as part:
                    return panorama_batch.process(part, run, group, lambda: guard(core, part, run))

            def heartbeat(done, total, calls):
                cur.execute(
                    "UPDATE panorama_runs SET progress=%s,updated_at=now() WHERE id=%s AND state='running'",
                    (dump(dict(done=done, total=total, calls=calls)), origin),
                )
                cur.connection.commit()

            rejected = {
                x["fingerprint"] for x in query(
                    cur,
                    """SELECT DISTINCT fingerprint FROM panorama_calls
                       WHERE scope=%s AND state='核验失败' AND fingerprint=ANY(%s)""",
                    (scope, [x[3] for x in missing]),
                )
            }
            cur.connection.commit()
            batched = panorama_batch.execute_many(missing, process, heartbeat, rejected)
        for x, scene, spec, fp in specs:
            item = scene + ":" + x["key"]
            redo = force == item
            if fp in hits and not redo:
                h = hits[fp]
                details = dict(h["data"], origin=h["origin"], ai_called=False, cost=0, usage={})
            elif fp in batched:
                details = batched[fp]
            elif paid and (not force or redo):
                cur.execute(
                    "UPDATE panorama_runs SET progress=%s, updated_at=now() WHERE id=%s",
                    (dump(dict(counters, total=len(specs), item=item)), origin),
                )
                cur.connection.commit()
                details = ai.execute(cur, run, spec, lambda: guard(core, cur, run), redo)
            else:
                details = dict(state="待生成", ai_called=False, spec=spec)
            if details["state"] != "成功":
                tasks.append(dict(key=item, state=details["state"]))
                counters["remaining"] += 1
            if details["ai_called"]:
                counters["calls"] += int(details.get("batchMeteredHere", True))
                counters["cost"] += details.get("cost") or 0
                counters["unpriced"] += int(details.get("cost") is None)
                counters["tokens"] += sum(
                    details.get("usage", {}).get(k, 0) or 0 for k in ("prompt_tokens", "completion_tokens")
                )
            elif details["state"] == "成功":
                counters["aiReuse"] += 1
            stages[scene][details["state"]] += 1
            ai.apply(x, scene, details)

    analyze(rows)
    enrich(rows, cat, rules)
    data = dict(rows=rows, rules=rules, catalog=cat, months=run["months"])
    result = board(data)
    refs = [x["key"] for x in rows if x["kind"] == "issue" and not x["reason"]][:8]
    facts = dict(
        months=run["months"], metrics=result["metrics"], categories=result["big"], status=result["status"]
    )
    summary = dict(key=inp["combo"], kind="summary", refs=refs, reason="", facts=facts)
    apply_edit(summary, inp["edits"], rules, [facts, refs])
    if summary.get("evidence"):
        summary["refs"] = summary["evidence"].split(",")
    if refs:
        analyze([summary], facts)
    rows.append(summary)
    result.update(comment=summary.get("comment"), hypothesis=summary.get("hypothesis"))
    audit = coverage(cat["standards"], rows)
    counters["pending"] = sum(
        bool(
            x.get("stale")
            or (
                not x.get("reason")
                and (
                    x.get("cause") == "待确认"
                    or x.get("decision") in ("待确认", "依据不足")
                    or x.get("value") == "待确认"
                )
            )
        )
        for x in rows
    )
    progress = dict(counters, stages=stages)
    progress["pendingByStage"] = dict(
        Counter(
            "修订待复核"
            if x.get("stale")
            else {"issue": "现场归因", "pair": "复发复判", "highlight": "亮点评价"}[x["kind"]]
            for x in rows
            if x.get("stale")
            or (
                not x.get("reason")
                and (
                    x.get("cause") == "待确认"
                    or x.get("decision") in ("待确认", "依据不足")
                    or x.get("value") == "待确认"
                )
            )
        )
    )
    run["result"] = dict(
        rows=rows, board=result, sources=reconcile(rows), coverage=audit, tasks=tasks, progress=progress
    )
    return progress


def worker(core, id, scope):
    try:
        with db(core) as cur:
            run = find(cur, dict(scope=scope), id)
            progress = calculate(core, cur, run)
            guard(core, cur, run)
            inp = run["inputs"]
            for m, fp in sorted(inp["hashes"].items()):
                if inp["diffs"][m]["reuse"]:
                    continue
                cur.execute(
                    """INSERT INTO panorama_months VALUES(%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING""",
                    (scope, m, fp, id, dump(inp["manifests"][m]), dump(run["monthly"][m])),
                )
            state = "partial" if progress.get("remaining") or progress.get("pending") else "ready"
            cur.execute(
                """UPDATE panorama_runs SET state=%s,result=%s,progress=%s,updated_at=now()
                WHERE id=%s AND state='running'""",
                (state, dump(run["result"]), dump(progress), id),
            )
    except Exception as exc:
        logging.error("panorama job %s failed: %s", id, type(exc).__name__)
        with db(core) as cur:
            cur.execute(
                "UPDATE panorama_runs SET state='failed',updated_at=now() WHERE id=%s AND state='running'",
                (id,),
            )
            cur.execute(
                "UPDATE panorama_calls SET state='费用待核' WHERE origin=%s AND state='calling'", (id,)
            )


def recover(cur, scope):
    cur.execute(
        """UPDATE panorama_runs SET state='failed' WHERE state='running'
        AND scope=%s AND updated_at<now()-interval '10 minutes' RETURNING id""",
        (scope,),
    )
    ids = [x["id"] for x in cur.fetchall()]
    if ids:
        cur.execute(
            "UPDATE panorama_calls SET state='费用待核' WHERE origin=ANY(%s) AND state='calling'", (ids,)
        )
