"""One authenticated API surface, including frozen history, paged evidence and isolated drafts."""

import copy
import logging
from threading import Thread
from types import SimpleNamespace
from psycopg2.errors import SerializationFailure

from flask import jsonify, request, Response

from panorama_data import access, directory, dump, months_of, query
from panorama_engine import SCENES, validate, validate_edit
from panorama_stats import board, contains
from panorama_store import (
    calculate,
    capture,
    current,
    db,
    delta,
    draft,
    find,
    materialize,
    recover,
    start,
    worker,
)
from panorama_export import offline


def require(a, *flags):
    if not set(flags) <= set(a["rights"]):
        raise PermissionError()


def meta(run, a):
    data = materialize(run)
    result = {
        k: data[k]
        for k in (
            "id",
            "months",
            "rules",
            "at",
            "rev",
            "models",
            "diffs",
            "state",
            "progress",
            "board",
            "sources",
            "algorithm",
        )
    }
    result["signature"] = run["signature"]
    result["tables"] = data["catalog"]["tables"]
    if "detail" in a["rights"]:
        result.update(coverage=data["coverage"], tasks=data["tasks"][:50])
    else:
        result["rules"] = {k: v for k, v in result["rules"].items() if k not in ("mapping", "tags", "routes")}
    return result


def pagination(body, rows):
    size = min(100, max(1, int(body.get("size", 15))))
    at = max(0, int(body.get("page", 1)) - 1) * size
    return dict(total=len(rows), items=rows[at : at + size])


def evidence(data, body, a):
    require(a, "detail")
    cat = data["catalog"]
    kind = body.get("kind", "issue")
    f = body.get("filters", {})
    rows = data["rows"]
    if kind == "station":
        rows = [dict(x, key="t" + str(x["id"]), kind=kind) for x in data["board"]["stations"]]
        if f.get("state") or "missing" in f:
            view = board(
                data, {k: v for k, v in f.items() if k in ("dept", "dim", "station", "area", "table")}
            )
            rows = [dict(x, key="t" + str(x["id"]), kind=kind) for x in view["stations"]]
            f = {k: v for k, v in f.items() if k not in ("dept", "dim", "table")}
    elif kind == "standard":
        rows = list(cat["standards"].values())
    else:
        rows = [x for x in rows if x["kind"] == kind]
    if body.get("ref"):
        rows = [x for x in rows if x["key"] == body["ref"]]
    else:
        rows = [x for x in rows if contains(x, f)]
        for key in (
            "active",
            "linked",
            "complete",
            "archived",
            "conflict",
            "mismatch",
            "high",
            "ban",
            "example",
            "recommend",
            "is_excellent",
            "missing",
            "candidate",
            "aiSpecial",
            "state",
            "decision",
            "special",
            "ruleCause",
        ):
            if key in f:
                rows = [x for x in rows if x.get(key) == f[key]]
        if f.get("included"):
            rows = [x for x in rows if not x.get("reason")]
        if f.get("excluded"):
            rows = [x for x in rows if x.get("reason")]
        if f.get("exceptions"):
            rows = [
                x
                for x in rows
                if x.get("stale")
                or x.get("conflict")
                or x.get("missing_record")
                or (x["kind"] == "issue" and not x.get("description"))
            ]
        if f.get("validCodes"):
            rows = [x for x in rows if x.get("codes") and not x.get("mismatch")]
        if f.get("unique"):
            rows = [x for x in rows if x.get("ruleCause") not in (None, "待确认")]
        if body.get("anomaly"):
            rows = [
                x
                for x in rows
                if any(x.get(k) for k in ("stale", "conflict", "mismatch", "missing_record", "reason"))
                or x.get("cause") == "待确认"
                or x.get("decision") in ("待确认", "依据不足")
                or x.get("value") == "待确认"
                or x.get("group") == "零候选"
            ]
        if body.get("changed"):
            rows = [x for x in rows if x.get("change")]
        q = str(body.get("q", "")).strip().lower()
        if q:
            rows = [
                x
                for x in rows
                if q
                in " ".join(
                    str(v) for k, v in x.items() if k not in ("ai", "raw", "revision", "change")
                ).lower()
            ]
    page = pagination(body, rows)
    index = {x["key"]: x for x in data["rows"]}
    output = []
    for x in page["items"]:
        item = dict(x)
        if "ai" not in a["rights"]:
            item.pop("ai", None)
        if kind == "issue":
            item["standard"] = cat["standards"].get(str(x.get("external")))
        if kind in ("pair", "summary"):
            item["proof"] = [
                {
                    k: index[ref].get(k)
                    for k in (
                        "key",
                        "day",
                        "name",
                        "description",
                        "rectification_at",
                        "rectification_note",
                        "status",
                        "feedback",
                    )
                }
                for ref in x.get("refs", [])
                if ref in index
            ]
        output.append(item)
    return dict(page, items=output)


def edit(core, cur, a, body, months, d):
    require(a, "detail")
    scope = a["scope"]
    if d["rev"] != body.get("rev"):
        raise ValueError("已有其他人更新草稿，请重新检查。")
    before = d["body"]
    after = copy.deepcopy(before)
    keys = body.get("keys", [])
    if "rules" in body:
        require(a, "rules")
        validate(body["rules"])
        after["rules"] = body["rules"]
    elif body.get("restore"):
        require(a, "rules", "edit")
        prior = find(cur, a, body["restore"])
        if prior["months"] != months or not prior["result"]:
            raise ValueError("请选择同月份的成功版本。")
        after["rules"] = prior["inputs"]["rules"]
        for x in prior["result"]["rows"]:
            after["edits"].pop(x["key"], None)
        after["edits"].update(prior["inputs"]["edits"])
    else:
        require(a, "edit")
        if not isinstance(keys, list) or not 1 <= len(keys) <= 100:
            raise ValueError("每次选择 1 至 100 条。")
    run = capture(core, cur, a, months, before, d["rev"])
    if body.get("signature") != run["signature"]:
        raise ValueError("上游记录或配置已改变，请刷新预览后再编辑。")
    calculate(core, cur, run, True)
    index = {x["key"]: x for x in run["result"]["rows"]}
    if "rules" not in body and not body.get("restore"):
        for key in keys:
            row = index[key]
            old = after["edits"].pop(key, {})
            if body.get("undo"):
                continue
            values = {**({} if row.get("stale") else old.get("values", {})), **body["values"]}
            if not values:
                raise ValueError("请填写调整内容。")
            validate_edit(row, values, after["rules"])
            if "evidence" in values:
                refs = values["evidence"].split(",")
                if any(k not in index or index[k]["kind"] != "issue" or index[k]["reason"] for k in refs):
                    raise ValueError("请选择范围内的有效问题。")
                values["evidence"] = ",".join(dict.fromkeys(refs))
            revision = row["revision"]
            if row["kind"] == "issue":
                if not values.keys() <= {"cause", "description"}:
                    revision = row["fullRevision"]
            after["edits"][key] = dict(
                values=values,
                revision=revision,
                actor=a["actor"],
                at=run["inputs"]["at"],
                reason=body.get("reason", "")[:300],
            )
    updated = capture(core, cur, a, months, after, d["rev"] + 1)
    stats = calculate(core, cur, updated, True)

    def meaningful(row):
        return {k: v for k, v in row.items() if k not in ("reuse", "ai", "revision", "fullRevision")}

    impacted = [x for x in updated["result"]["rows"] if meaningful(x) != meaningful(index.get(x["key"], {}))]
    if before["rules"] != after["rules"] and not impacted:
        impacted = list(updated["result"]["rows"])
    updated_keys = {x["key"] for x in updated["result"]["rows"]}
    impacted.extend(x for x in run["result"]["rows"] if x["key"] not in updated_keys)
    result = dict(
        months=sorted({x["month"] for x in impacted if x.get("month")}),
        issues=sum(x["kind"] == "issue" for x in impacted),
        count=len(impacted),
        stations=len({x["station"] for x in impacted if x.get("station")}),
        before=run["result"]["board"]["metrics"],
        after=updated["result"]["board"]["metrics"],
        progress=stats,
        signature=updated["signature"],
    )
    if body.get("save"):
        reason = body.get("reason", "").strip()
        if not 1 <= len(reason) <= 300 or result["signature"] != body.get("confirmed"):
            raise ValueError("请填写调整原因并核对影响后保存。")
        cur.execute(
            """INSERT INTO panorama_drafts AS d(scope,rev,body) VALUES(%s,%s,%s)
            ON CONFLICT(scope) DO UPDATE SET rev=excluded.rev,body=excluded.body WHERE d.rev=%s RETURNING rev""",
            (scope, d["rev"] + 1, dump(after), d["rev"]),
        )
        if not cur.fetchone():
            raise ValueError("草稿已更新，请重新检查。")

        def changes(src, other):
            return dict(
                months=months,
                version=body.get("id"),
                rules=src["rules"] if src["rules"] != other["rules"] else None,
                edits={
                    k: src["edits"].get(k)
                    for k in src["edits"].keys() | other["edits"].keys()
                    if src["edits"].get(k) != other["edits"].get(k)
                },
            )

        cur.execute(
            """INSERT INTO panorama_changes(scope,actor,reason,before_data,after_data) VALUES(%s,%s,%s,%s,%s)""",
            (scope, a["actor"], reason, dump(changes(before, after)), dump(changes(after, before))),
        )
    return result


def dispatch(core, cur, op, b):
    uid = core.get_current_request_user()["id"]
    a = access(core, cur, uid)
    scope = a["scope"]
    if op == "directory":
        versions = query(
            cur,
            """SELECT DISTINCT ON (m.month) m.month,m.origin FROM panorama_months m
            WHERE m.scope=%s ORDER BY m.month,m.origin DESC""",
            (scope,),
        )
        return dict(
            months=directory(cur, a),
            versions={m["month"]: m["origin"] for m in versions},
            rights=a["rights"],
            library=a["library"],
            geo=a["geo"],
            scenes=SCENES,
        )
    if op == "audit":
        require(a, "detail")
        return dict(
            items=query(
                cur,
                """SELECT * FROM panorama_changes WHERE scope=%s ORDER BY id DESC
                                      LIMIT 20 OFFSET %s""",
                (scope, max(0, int(b.get("page", 1)) - 1) * 20),
            )
        )
    if op == "status":
        recover(cur, scope)
        cur.execute("SELECT id,state,progress FROM panorama_runs WHERE scope=%s AND id=%s", (scope, b["id"]))
        row = cur.fetchone()
        if not row:
            raise PermissionError()
        if "detail" not in a["rights"]:
            row["progress"].pop("item", None)
        return row
    if b.get("id") and op in ("open", "detail", "filter", "export", "compare"):
        run = find(cur, a, b["id"])
        if not run["result"]:
            raise ValueError("该版本尚未完成。")
        if op == "compare":
            require(a, "detail")
            prev = find(cur, a, b["other"])
            if not prev["result"]:
                raise ValueError("只能比较成稿。")

            def flat(r):
                return {k: v for m in r["inputs"]["manifests"].values() for k, v in m.items()}

            return dict(
                **delta(flat(prev), flat(run)),
                before=prev["result"]["board"]["metrics"],
                after=run["result"]["board"]["metrics"],
                rules=[k for k, v in run["inputs"]["rules"].items() if v != prev["inputs"]["rules"].get(k)],
            )
    else:
        months = months_of(b.get("months"))
        if op == "history":
            return dict(
                items=query(
                    cur,
                    """SELECT id,months,state,progress-'item' AS progress,created_at,signature FROM panorama_runs
                WHERE scope=%s AND months=%s ORDER BY id DESC LIMIT 20 OFFSET %s""",
                    (scope, months, max(0, int(b.get("page", 1)) - 1) * 20),
                )
            )
        d = draft(cur, scope)
        if op == "edit":
            return edit(core, cur, a, b, months, d)
        run = capture(core, cur, a, months, d["body"], d["rev"])
        if op == "plan":
            recover(cur, scope)
            hit = current(cur, run)
            if hit and "detail" not in a["rights"]:
                hit["progress"].pop("item", None)
            cur.execute(
                """SELECT id,created_at FROM panorama_runs WHERE scope=%s AND months=%s
                         AND state IN ('ready','partial') ORDER BY id DESC LIMIT 1""",
                (scope, months),
            )
            last = cur.fetchone()
            payload = dict(
                signature=run["signature"],
                rev=d["rev"],
                diffs=run["inputs"]["diffs"],
                hit=hit,
                last=last,
                rules=d["body"]["rules"] if "rules" in a["rights"] else None,
            )
            if not hit:
                payload["progress"] = calculate(core, cur, run, True)
            else:
                payload["progress"] = dict(hit["progress"], calls=0, cost=0, tokens=0)
            return payload
        if op == "start":
            require(a, "generate")
            paid = b.get("paid") is True
            force = b.get("force")
            if b.get("signature") != run["signature"]:
                raise ValueError("输入已变化，请重新检查计划。")
            if paid:
                require(a, "ai", "detail")
            if force:
                require(a, "force", "ai", "detail")
                calculate(core, cur, run, True)
                if (
                    not paid
                    or b.get("confirm") != force
                    or not any(
                        force == k + ":" + x["key"] for x in run["result"]["rows"] for k in x.get("ai", {})
                    )
                ):
                    raise ValueError("请二次确认指定的 AI 项目。")
                run.pop("result")
            recover(cur, scope)
            # Freeze the input under a repeatable snapshot. Claims must then see the
            # winner of any concurrent generation after waiting on the advisory lock.
            cur.connection.commit()
            if access(core, cur, uid, "generate")["scope"] != scope:
                raise PermissionError()
            id, create = start(cur, run, paid, force)
            cur.connection.commit()
            if create:
                Thread(target=worker, args=(core, id, scope), daemon=True).start()
            return dict(id=id, reused=not create)
        if op not in ("preview", "detail", "filter"):
            raise ValueError("请选择有效版本。")
        calculate(core, cur, run, True)
    data = materialize(run)
    if op == "detail":
        return evidence(data, b, a)
    f = {
        k: v
        for k, v in b.get("filters", {}).items()
        if k in ("area", "dept", "station", "table", "dim") and v
    }
    if op in ("filter", "export"):
        view = board(data, f, data["board"]) if f else data["board"]
        if op == "export":
            require(a, "export")
            return Response(
                offline(data, view, f, "detail" in a["rights"]),
                content_type="text/html; charset=utf-8",
                headers={"Content-Disposition": f'attachment; filename="panorama-{run["id"]}.html"'},
            )
        return view
    return meta(run, a)


def register_panorama(app, context):
    core = SimpleNamespace(**context)

    @app.post("/api/operations/panorama/<op>")
    def panorama(op):
        try:
            with db(core) as cur:
                # get_db_connection has already set a session-level actor in its own transaction.
                cur.connection.commit()
                cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                out = dispatch(core, cur, op, request.get_json(silent=True) or {})
                return (
                    out
                    if isinstance(out, Response)
                    else Response(
                        dump(out), mimetype="application/json", headers={"Cache-Control": "private, no-store"}
                    )
                )
        except PermissionError:
            return jsonify(error="当前账号没有此权限或没有共同授权的站点及检查表范围。"), 403
        except SerializationFailure:
            return jsonify(error="其他用户刚更新了草稿或任务，请重新核对。"), 409
        except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
            return jsonify(
                error=str(exc)
                if isinstance(exc, ValueError) and str(exc)[:1] > "\u3000"
                else "输入有误，请检查所选范围和字段。"
            ), 400
        except Exception as exc:
            logging.error("panorama %s: %s", op, type(exc).__name__)
            return jsonify(error="画像服务暂不可用，请核查数据库迁移与权限。"), 500
