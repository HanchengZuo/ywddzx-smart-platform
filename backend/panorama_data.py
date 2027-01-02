"""Read-only integration with the registration, registry and versioned standards tables."""

import hashlib
import json
import re
from zoneinfo import ZoneInfo

import highlights

TZ = ZoneInfo("Asia/Shanghai")


def dump(obj):
    return json.dumps(
        obj, sort_keys=True, ensure_ascii=False, default=str, separators=(",", ":"), allow_nan=False
    )


def digest(obj):
    return hashlib.sha256(dump(obj).encode()).hexdigest()


def months_of(values):
    if (
        not isinstance(values, list)
        or not values
        or any(
            not isinstance(m, str) or not re.fullmatch(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])", m) for m in values
        )
    ):
        raise ValueError("请至少选择一个有效月份（YYYY-MM）。")
    return sorted(set(values))


def access(core, cur, uid, *required):
    user = core.get_user_by_id(cur, uid)
    if not user or user["account_status"] != "active":
        raise PermissionError()
    p = core.get_effective_permissions(cur, user)
    if not p.get("view_panorama") or not all(p.get("panorama_" + k) for k in required):
        raise PermissionError()
    if user["role"] != "root":
        cur.execute("SELECT is_visible FROM system_page_visibility WHERE page_key='/operations/panorama'")
        if not (cur.fetchone() or {}).get("is_visible", True):
            raise PermissionError()
    if not highlights.can_list(core, cur, user):
        raise PermissionError()
    (sw, sp), (tw, tp) = core.scheduling_map_scope(cur, user)
    for fn, where, params, col, flag in (
        (core.append_station_region_scope_filter, sw, sp, "s.region", "limit_issue_station_region_scope"),
        (core.append_inspection_table_scope_filter, tw, tp, "t.id", "limit_issue_inspection_table_scope"),
    ):
        if not fn(cur, user, where, params, col, flag, p):
            raise PermissionError()
    if not (
        core.can_view_all_inspection_issues(cur, user) or core.can_view_region_inspection_issues(cur, user)
    ):
        if not core.can_view_own_inspection_issues(cur, user) or not user.get("station_id"):
            raise PermissionError()
        sw.append("s.id=%s")
        sp.append(user["station_id"])
    if user["role"] == "station_manager":
        sw.append("s.id=%s")
        sp.append(user.get("station_id"))
    cur.execute("SELECT s.id FROM stations s WHERE " + " AND ".join(sw or ["TRUE"]) + " ORDER BY 1", sp)
    stations = [r["id"] for r in cur.fetchall()]
    cur.execute(
        "SELECT t.id FROM inspection_tables t WHERE " + " AND ".join(tw or ["TRUE"]) + " ORDER BY 1", tp
    )
    tables = [r["id"] for r in cur.fetchall()]
    if not stations or not tables:
        raise PermissionError()
    iw, ip = core.build_issue_list_visibility_scope(cur, user)
    hw, hp = (core.build_issue_list_visibility_scope(cur, user, for_highlights=True)
              if core.should_hide_pending_audit_flow_for_user(user) else (iw, ip))
    rw = []
    core.append_pending_audit_inspection_visibility_filter(user, rw)
    library = bool(p.get("view_inspection_standards"))
    geo = bool(p.get("view_station_map"))
    scope = digest(
        [
            stations,
            tables,
            iw,
            ip,
            rw,
            library,
            geo,
            bool(p.get("hide_inspector_contact_info") and user["role"] != "root"),
        ]
    )
    return dict(
        scope=scope,
        stations=stations,
        tables=tables,
        iw=iw,
        hw=hw,
        hp=hp,
        ip=ip,
        rw=rw,
        library=library,
        geo=geo,
        actor=uid,
        rights=[k[9:] for k in p if k.startswith("panorama_") and p[k]],
    )


def query(cur, sql, params=()):
    cur.execute(sql, params)
    return [dict(x) for x in cur.fetchall()]


def directory(cur, a, months=None):
    valid = "s.id=ANY(%s) AND t.id=ANY(%s)"
    params = [a["stations"], a["tables"]]
    sources = [
        (
            "record",
            "ins.inspection_date",
            """FROM inspections ins JOIN stations s ON s.id=ins.station_id
          JOIN inspection_tables t ON t.id=ins.inspection_table_id
          LEFT JOIN inspection_batches b ON b.id=ins.batch_id AND b.station_id=ins.station_id""",
            a["rw"],
            [],
            """ins.id, ins.batch_id, b.batch_date, ins.inspector_completion_status AS confirmation,
          ins.inspector_completed_at, ins.sign_status, ins.station_manager_signed_at, ins.checklist_version_id""",
        ),
        (
            "issue",
            "coalesce(ins.inspection_date,i.created_at::date)",
            """FROM issues i JOIN stations s ON s.id=i.station_id
          JOIN inspection_tables t ON t.id=i.inspection_table_id
          LEFT JOIN inspections ins ON ins.id=i.inspection_id AND ins.station_id=i.station_id
             AND ins.inspection_table_id=i.inspection_table_id""",
            a["iw"],
            a["ip"],
            """i.id, i.inspection_id, i.created_at, i.standard_id AS external, i.standard_detail_text,
          i.internal_standard_id AS codes, i.internal_standard_detail_text, i.description, i.status, i.audit_status,
          i.audited_at,i.rectification_result,i.rectification_note,i.rectification_at,i.review_result,i.review_note,
          i.review_at,i.is_excellent,coalesce(i.checklist_version_id,ins.checklist_version_id) AS checklist_version_id,
          ins.inspector_completion_status AS confirmation,ins.sign_status,ins.station_manager_signed_at,
          ins.id IS NULL AS missing_record""",
        ),
        (
            "highlight",
            "i.created_at::date",
            highlights.JOINS,
            a["hw"],
            a["hp"],
            "i.id,i.created_at,i.description,i.audit_status,i.audited_at,i.checklist_version_id,i.photo_path IS NOT NULL AS photo",
        ),
    ]
    rows = []
    for kind, date, joins, cond, args, fields in sources:
        month = "to_char(" + date + ",'YYYY-MM')"
        where = " AND ".join([valid, *cond])
        if months is None:
            rows.extend(query(cur, f"SELECT DISTINCT {month} AS month {joins} WHERE {where}", params + args))
        else:
            sql = f"""SELECT {fields}, s.id AS station,t.id AS tid,{date} AS day,{month} AS month
                      {joins} WHERE {where} AND {month}=ANY(%s) ORDER BY 1"""
            for row in query(cur, sql, params + args + [months]):
                rows.append(dict(row, key=kind[0] + str(row["id"]), kind=kind))
    if months is None:
        return sorted({x["month"] for x in rows if x["month"]}, reverse=True)
    issues = {x["id"]: x for x in rows if x["kind"] == "issue"}
    if issues:
        for e in query(
            cur,
            """SELECT issue_id,round_no,action_type,created_at,from_status,to_status,result
                    FROM inspection_issue_flow_history WHERE issue_id=ANY(%s) ORDER BY created_at,id""",
            (list(issues),),
        ):
            issues[e.pop("issue_id")].setdefault("events", []).append(e)
    return json.loads(dump(rows))


def catalogs(core, cur, a):
    coords = "latitude,longitude," if a["geo"] else ""
    stations = {
        str(s["id"]): s
        for s in query(
            cur,
            f"""SELECT id,station_name AS name,region AS area,
        {coords} is_consolidated,asset_type,status FROM stations WHERE id=ANY(%s) ORDER BY id""",
            (a["stations"],),
        )
    }
    tables = {}
    for t in query(
        cur,
        """SELECT t.id,t.table_name AS name,t.checklist_mode AS mode,v.id AS version,
         v.version_name,v.version_number FROM inspection_tables t LEFT JOIN inspection_checklist_versions v
         ON v.inspection_table_id=t.id WHERE t.id=ANY(%s) ORDER BY t.id,v.version_number""",
        (a["tables"],),
    ):
        tables[str(t["id"])] = dict(t, version=None, version_number=None, version_name=None)
        if t["version"]:
            tables[f"{t['id']}:{t['version']}"] = t
    standards = {}
    if a["library"]:
        for eid, row in core.fetch_external_standard_map(cur, include_original=True).items():
            tid = row["inspection_table_id"]
            if tid in a["tables"]:
                standards[str(eid)] = dict(
                    id=eid,
                    tid=tid,
                    version=row.get("checklist_version_id"),
                    version_name=row.get("version_name"),
                    table_active=row.get("table_active"),
                    standard_enabled=row.get("standard_enabled"),
                    active_version=row.get("active_version_number"),
                    active=bool(row.get("is_active")),
                    fields=row["original_fields"],
                    candidates=[],
                )
        links = query(
            cur,
            """SELECT l.external_standard_id AS external,l.external_inspection_table_id AS tid,
            i.id,i.internal_standard_id AS code,i.content,i.is_active AS active
            FROM inspection_internal_standard_links l JOIN inspection_internal_standards i
            ON l.internal_standard_id=i.id WHERE l.external_inspection_table_id=ANY(%s) ORDER BY i.id""",
            (a["tables"],),
        )
        tags = core.fetch_internal_standard_custom_tags(cur, sorted({x["id"] for x in links}))
        for x in links:
            std = standards.get(str(x.pop("external")))
            if std and std["tid"] == x.pop("tid"):
                x["tags"] = [
                    {k: t[k] for k in ("id", "group_id", "group_name", "tag_name")}
                    for t in tags.get(x["id"], [])
                ]
                std["candidates"].append(x)
    return json.loads(dump(dict(stations=stations, tables=tables, standards=standards)))


def table_key(tid, version):
    return f"{tid}:{version}" if version else str(tid)
