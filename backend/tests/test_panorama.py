"""No real AI. Database tests create an isolated schema only on an explicit local test socket."""

import os
import time
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from types import SimpleNamespace
from unittest.mock import patch

import psycopg2
from psycopg2.extras import RealDictCursor
from panorama_data import access, digest, dump, months_of
from panorama_engine import DEFAULT, classify, cause_basis, prepare, similarity, validate, validate_edit
from panorama_stats import board, density_score, enrich, metrics, quartiles, score, visits
from panorama_ai import parse
from panorama_export import offline
import panorama_store as store

PATH = "物因/设备设施缺陷/渗漏破损"


def issue(i, day):
    return dict(
        id=i,
        key="i" + str(i),
        kind="issue",
        tid=1,
        checklist_version_id=1,
        station=1,
        description="设备渗漏",
        external=101,
        day=day,
        month=day[:7],
        rectification_result=None,
        audit_status="approved",
        status="待整改",
    )


def catalog():
    return dict(
        tables={"1": dict(name="设备设施", mode="offline", version_number=1)},
        stations={"1": dict(id=1, name="甲", area="甲区"), "2": dict(id=2, name="乙", area="乙区")},
        standards={},
    )


def rows():
    out = []
    for i in range(5, 9):
        x = issue(i, f"2026-{i:02d}-01")
        out.extend(
            [
                x,
                dict(
                    kind="record",
                    key="r" + str(i),
                    id=i,
                    station=1,
                    tid=1,
                    checklist_version_id=1,
                    day=x["day"],
                    month=x["month"],
                ),
            ]
        )
    return out


def calc(data):
    return prepare(data, catalog(), DEFAULT, {}, lambda stage, dep, fn, row: fn())


class PanoramaTest(unittest.TestCase):
    def test_month(self):
        self.assertEqual(months_of(["2026-07", "2025-12", "2026-07"]), ["2025-12", "2026-07"])
        for bad in ([], None, ["2026-00"], ["2026-13"], ["2026-01-02"], ["2026-2"]):
            with self.assertRaises(ValueError):
                months_of(bad)

    def test_registry(self):
        def standard(i, values, active=True):
            tags = [
                dict(group_name="归因" + g + "级分类", id=i * 10 + j, tag_name=t)
                for j, (g, t) in enumerate(zip("一二三", values.split("/")))
            ]
            return dict(tags=tags, code="CS" + str(i), active=active, content="渗漏")

        s = dict(candidates=[standard(1, PATH), standard(2, PATH)], id=101, tid=1, active=True, version=1)
        x = dict(issue(1, "2026-06-01"), codes="CS2、CS1、CS2")
        self.assertEqual(cause_basis(x, classify(s, DEFAULT), DEFAULT)["cause"], PATH)
        s["candidates"][1] = standard(2, DEFAULT["paths"][0])
        self.assertEqual(cause_basis(x, classify(s, DEFAULT), DEFAULT)["cause"], "待确认")
        s["candidates"][1]["active"] = False
        self.assertTrue(cause_basis(x, classify(s, DEFAULT), DEFAULT)["mismatch"])
        x.pop("codes")
        self.assertEqual(cause_basis(x, s, DEFAULT)["cause"], PATH)
        s["active"] = False
        self.assertEqual(cause_basis(x, classify(s, DEFAULT), DEFAULT)["cause"], "待确认")

    def test_specific_defects_need_observation(self):
        from panorama_ai import apply
        path = "物因/维护保养不到位/锈蚀老化"
        x = dict(issue(1, "2026-05-01"), description="卸油口接地螺栓未拧紧")
        std = dict(tid=1, version=1, active=True, candidates=[dict(valid=True, path=path)])
        x.update(cause_basis(x, std, DEFAULT))
        self.assertEqual(x["cause"], "待确认")
        apply(x, "cause", dict(output=dict(choice=path)))
        self.assertEqual(x["cause"], "待确认")
        x["description"] = "阀门渗漏"
        x.update(cause_basis(x, std, DEFAULT))
        self.assertIn(PATH, x["supplemental"])
        apply(x, "cause", dict(output=dict(choice=PATH)))
        self.assertIn("非绑定", x["basis"])
        x["description"] = "卸油口接地螺栓锈蚀"
        self.assertEqual(cause_basis(x, std, DEFAULT)["cause"], path)

    def test_generic_standard_is_not_proof(self):
        std = dict(tid=1, version=1, active=True, candidates=[dict(valid=True, path=PATH)],
                   fields=[dict(label="检查主题", value="其他对生产经营有影响的问题隐患"),
                           dict(label="检查内容", value="/")])
        x = issue(1, "2026-05-01")
        out = cause_basis(x, std, DEFAULT)
        self.assertEqual(out["cause"], "待确认")
        self.assertEqual(set(out["options"]), set(DEFAULT["paths"]))
        std["fields"][1]["value"] = "设备渗漏"
        self.assertEqual(cause_basis(x, std, DEFAULT)["cause"], PATH)

    def test_isolate_failed_evidence(self):
        from panorama_batch import execute_many
        seen = []
        def work(group):
            seen.append(len(group))
            return {fp: dict(state="成功") for fp, _, _ in group}
        execute_many([(dict(key=str(i)), "cause", {}, str(i)) for i in range(6)],
                     work, lambda *args: None, {"2", "3"})
        self.assertEqual(sorted(seen), [1, 1, 4])

    def test_recurrence_needs_prior_feedback(self):
        from panorama_ai import apply
        first = dict(date="2026-05-01", result="已整改")
        spec = dict(evidence=[first, dict(date="2026-08-01")])
        for stamp, valid in [(None, False), ("2026-07-01", True), ("2026-08-02", False),
                             ("2026-07-31T18:00:00+00:00", False)]:
            first["feedbackAt"] = stamp
            x = {}
            apply(x, "pair", dict(spec=spec, output=dict(choice="整改后再发")))
            self.assertEqual(x["decision"], "整改后再发" if valid else "依据不足")
        first.update(result="站级无法整改", feedbackAt="2026-06-21")
        apply(x, "pair", dict(spec=spec, output=dict(choice="整改后再发")))
        self.assertEqual(x["decision"], "依据不足")

    def test_pair_and_state(self):
        x, y = issue(1, "2026-05-01"), issue(2, "2026-05-30")
        self.assertEqual(len(calc([x, y])), 2)
        y["day"] = "2026-05-31"
        pair = calc([x, y])[-1]
        self.assertEqual((pair["days"], pair["sim"]), (30, 1))
        self.assertEqual(similarity("a-b", "abc"), 0.8)
        self.assertIsNone(similarity("", "xxx"))
        y["status"] = "已销毁"
        self.assertEqual(len(calc([x, y])), 2)
        self.assertEqual(calc([x, y])[-1]["reason"], "已销毁")
        y["audit_status"] = "rejected"
        self.assertEqual(calc([y])[0]["reason"], "审核否决")
        with self.assertRaises(ValueError):
            validate_edit(x, {"score": 99}, DEFAULT)

    def test_stats(self):
        data = calc(rows())
        cat = catalog()
        enrich(data, cat, DEFAULT)
        view = board(
            dict(rows=data, rules=DEFAULT, catalog=cat, months=["2026-05", "2026-07"]),
            dict(dept="发展计划部", area="甲区", station="1", table="1:1", month=["2026-05", "2026-07"]),
        )
        self.assertEqual(view["metrics"]["n"], 2)
        self.assertEqual(view["metrics"]["visits"], 2)
        self.assertEqual(visits([dict(station=1, batch_id=9, batch_date="2026-05-01")] * 2, "批次"), 1)
        self.assertIsNone(metrics([], DEFAULT)["density"])
        self.assertEqual(density_score(1, [1, 1, 1], 2), 90)
        self.assertEqual(quartiles([0, 0]), [0, 0, 0])
        a = [dict(density=1, visits=10, n=10, rect=None, high=0, id=i) for i in range(60)]
        score(a, DEFAULT)
        self.assertEqual({x["grade"] for x in a}, {"蓝"})
        with self.assertRaises(ValueError):
            validate(dict(DEFAULT, weights=[10, 20, 30]))

    def test_permission_recheck_and_role_isolation(self):
        from unittest.mock import MagicMock

        cur = MagicMock()
        cur.fetchone.return_value = {"is_visible": True}
        cur.fetchall.return_value = [dict(id=1)]
        core = MagicMock()
        core.get_user_by_id.return_value = dict(
            role="station_manager", id=3, station_id=1, account_status="active"
        )
        p = dict(view_panorama=True, view_all_inspection_issues=True, panorama_detail=True)
        core.get_effective_permissions.return_value = p
        core.scheduling_map_scope.return_value = (([], []), ([], []))
        core.build_issue_list_visibility_scope.return_value = ([], [])
        a = access(core, cur, 3, "detail")
        self.assertEqual(a["stations"], [1])
        self.assertIn("s.id=%s", cur.execute.call_args_list[1].args[0])
        with self.assertRaises(PermissionError):
            access(core, cur, 3, "ai")
        p["panorama_detail"] = False
        with self.assertRaises(PermissionError):
            access(core, cur, 3, "detail")
        cur.fetchone.return_value = {"is_visible": False}
        with self.assertRaises(PermissionError):
            access(core, cur, 3)
        p["view_panorama"] = False
        with self.assertRaises(PermissionError):
            access(core, cur, 3)

    def test_confirmed_cause_and_late_feedback(self):
        x = issue(1, "2026-07-05")
        edits = {"i1": dict(revision=calc([x])[0]["revision"], values={"cause": PATH})}
        x.update(rectification_at="2026-09-01", rectification_result="已整改")

        def revised():
            return prepare([x], catalog(), DEFAULT, edits, lambda stage, dep, fn, row: fn())[0]

        self.assertEqual(revised()["cause"], PATH)
        self.assertEqual(revised()["month"], "2026-07")
        x["description"] = "不同设备"
        self.assertTrue(revised()["stale"])
        self.assertEqual(revised()["cause"], "待确认")
        self.assertEqual(edits["i1"]["values"]["cause"], PATH)

    def test_forbidden_and_video_confirmation(self):
        cat = catalog()
        cat["tables"]["1"]["mode"] = "online"
        cat["standards"]["101"] = dict(id=101, tid=1, fields=[dict(label="是否禁止项", value="是")])
        x = issue(1, "2026-05-01")
        x["confirmation"] = "待检查人确认"

        def video():
            return prepare([x], cat, DEFAULT, {}, lambda stage, dep, fn, row: fn())[0]

        self.assertEqual(video()["reason"], "视频未确认")
        x["confirmation"] = "已确认完成"
        self.assertTrue(video()["ban"])
        self.assertNotIn("cause", video())
        self.assertFalse(video()["reason"])

    def test_ai_and_export(self):
        spec = dict(refs=["i1"], options=[PATH])
        ans = dict(refs=["i1"], choice=PATH, text="检查", reason="渗漏")
        self.assertEqual(parse(dump(ans), spec), ans)
        for change in [dict(refs=["i2"]), dict(text="排名第一"), dict(choice="任意"), dict(text="999")]:
            with self.assertRaises(ValueError):
                parse(dump(dict(ans, **change)), spec)
        payload = dict(id=1, rules=DEFAULT, months=["2026-05"], at="now", rows=[])
        self.assertNotIn(
            "</script><img",
            offline(payload, dict(stations=[dict(name="</script><img")], trend=[], big={}), {}, False),
        )


@unittest.skipUnless(
    os.getenv("PANORAMA_TEST_SOCKET", "").startswith("/tmp/"), "requires isolated PostgreSQL socket"
)
class CacheTest(unittest.TestCase):
    def setUp(self):
        self.schema = "pano_" + uuid.uuid4().hex

        def connect():
            return psycopg2.connect(
                dbname="postgres",
                host=os.environ["PANORAMA_TEST_SOCKET"],
                port=os.environ["DB_PORT"],
                cursor_factory=RealDictCursor,
                options="-c search_path=" + self.schema,
            )

        self.core = SimpleNamespace(get_db_connection=connect)
        with store.db(self.core) as cur:
            cur.execute("CREATE SCHEMA " + self.schema)
            for name in ("runs", "cache", "months", "calls"):
                cur.execute(f"CREATE TABLE panorama_{name} (LIKE public.panorama_{name} INCLUDING ALL)")
        self.calls = []
        self.source = rows()
        self.rules = dict(DEFAULT, ai=["cause"])
        self.a = dict(scope=digest("test"), actor=1)
        self.failed_items = set()

        def invoke(spec, uid, called):
            called()
            self.calls.append(spec["refs"][0])
            time.sleep(0.015)
            if spec["refs"][0] in self.failed_items:
                return "核验失败", {}
            return "成功", dict(
                output=dict(choice=PATH, refs=spec["refs"], reason="渗漏", text="核验"), usage={}, cost=0.01
            )

        for fn, mock in [
            ("directory", lambda cur, a, m: deepcopy([x for x in self.source if x["month"] in m])),
            ("catalogs", lambda *args: catalog()),
            ("guard", lambda *args: None),
            ("ai.models", lambda scenes: dict(cause="mock")),
            ("ai.invoke", invoke),
        ]:
            p = patch("panorama_store." + fn, mock)
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self):
        with store.db(self.core) as cur:
            cur.execute("DROP SCHEMA " + self.schema + " CASCADE")

    def generate(self, seq):
        with store.db(self.core) as cur:
            run = store.capture(
                self.core,
                cur,
                self.a,
                months_of(["2026-0" + str(x) for x in seq]),
                dict(edits={}, rules=self.rules),
                0,
            )
            id, do = store.start(cur, run, True)
        if do:
            store.worker(self.core, id, self.a["scope"])
        with store.db(self.core) as cur:
            return store.find(cur, self.a, id)

    def test_batch_evidence(self):
        from panorama_batch import decode

        self.source = [issue(i, "2026-05-01") for i in range(1, 26)]

        def respond(items, uid, meta):
            meta.update(ai_called=True, usage={"prompt_tokens": 10}, cost=0.01)
            result = {k: [PATH.split("/")[-1], "渗漏", "核查"] for k, s in items.items()}
            if "i5" in result:
                result["i5"][0] = 1  # Even an in-range index is ambiguous and must not be accepted.
            return "核验失败", decode(dump(result), items)

        with patch("panorama_batch.send", respond):
            first = self.generate("5")
            self.assertEqual(first["progress"]["calls"], 5)
            self.assertEqual(first["progress"]["tokens"], 50)
            self.assertEqual(first["result"]["tasks"], [dict(key="cause:i5", state="核验失败")])
            second = self.generate("5")
            self.assertEqual(second["progress"]["aiReuse"], 24)
            self.assertEqual(self.calls, ["i5"])
            self.assertEqual(second["state"], "ready")

    def test_incremental(self):
        a = self.generate("567")
        self.assertEqual(a["state"], "partial")  # Three recurrence pairs await human review.
        self.assertFalse(a["result"]["tasks"])
        self.assertEqual(len(self.calls), 3)
        self.assertEqual(self.generate("756")["id"], a["id"])
        b = self.generate("5678")
        self.assertEqual(len(self.calls), 4)
        self.assertEqual(b["progress"]["stages"]["cause"]["reuse"], 3)
        self.assertEqual(b["progress"]["calls"], 1)
        c = self.generate("57")
        self.assertEqual(c["result"]["board"]["metrics"]["n"], 2)
        self.assertEqual(len(self.calls), 4)
        self.source[0]["rectification_result"] = "已整改"
        self.assertEqual(self.generate("567")["result"]["board"]["metrics"]["fixed"], 1)
        self.rules["weights"] = [30, 40, 30]
        self.assertNotEqual(self.generate("567")["id"], a["id"])
        self.assertEqual(len(self.calls), 4)
        self.source[0]["description"] = "设备有渗漏"
        d = self.generate("567")
        self.assertEqual(len(self.calls), 5)
        self.assertEqual(d["inputs"]["diffs"]["2026-05"]["modified"], 1)
        self.rules["tags"] = {"900": "无关"}
        self.assertEqual(self.generate("567")["id"], d["id"])
        self.source[0]["month"] = "2026-08"
        self.assertEqual(self.generate("567")["result"]["board"]["metrics"]["n"], 2)
        self.assertEqual(self.generate("8")["result"]["board"]["metrics"]["n"], 2)
        with store.db(self.core) as cur:
            with self.assertRaises(PermissionError):
                store.find(cur, dict(scope="another"), a["id"])

    def test_concurrent(self):
        with ThreadPoolExecutor(3) as pool:
            a, b, c = list(pool.map(self.generate, ["567", "765", "678"]))
        self.assertEqual(a["id"], b["id"])
        self.assertEqual(sorted(self.calls), ["i5", "i6", "i7", "i8"])

    def test_retry(self):
        self.failed_items.add("i6")
        self.assertEqual(self.generate("56")["state"], "partial")
        self.failed_items.clear()
        self.assertFalse(self.generate("65")["result"]["tasks"])
        self.assertEqual(self.calls, ["i5", "i6", "i6"])

    def test_ambiguous_charge_never_auto_resends(self):
        def timeout(spec, uid, called):
            called()
            self.calls.append("timeout")
            raise TimeoutError()

        with patch("panorama_store.ai.invoke", timeout):
            a = self.generate("5")
            b = self.generate("5")
        self.assertEqual(self.calls, ["timeout"])
        self.assertEqual(a["result"]["tasks"][0]["state"], "费用待核")
        self.assertEqual(b["result"]["tasks"][0]["state"], "费用待核")
