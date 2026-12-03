"""Orders 003-R7/R8: bounded P01 reachability diagnostic, PROPOSAL tests only. No world is
generated from study seeds and no diagnostic is run: control flow uses fakes, git is faked,
and measurement/event-bound semantics use scripted micro-worlds."""
import json
import os
import subprocess
import tempfile
import unittest

from util import MANIFEST, make_world, sup, Item, tl
from e001a import budget as B, calibrate as C, diagnostic as D, readiness as RD
from e001a.world import World, EventLimitExceeded

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
HEAD = "5b1f7f3a787f441f06b19c455723b4d45cf0e3e8"
ACT = "a" * 40
URL = RD.REVIEW_URL.format(123)


def gate_entry(**over):
    g = {"open": True, "manifest_sha256": MANIFEST["_sha256"], "diagnostic_review_id": 123, "authorized_by": URL,
         "reviewed_head": HEAD, "code_sha256": RD.code_sha256(), "plan_sha256": D.plan_sha256()}
    g.update(over)
    return g


def write_gates(d, entry, **others):
    p = os.path.join(d, "gates.json")
    gates = {s: {"open": False} for s in ("A_pilot_smoke", "B_calibration", "C_dev_tuning", "D_heldout", "F_sweep")}
    gates.update(others)
    if entry is not None:
        gates[D.DIAG_GATE] = entry
    with open(p, "w") as fh:
        json.dump(gates, fh)
    return p


def fake_git(parents=(ACT, HEAD), changed=(D.GATES_REL,), dirty=(), fail=False):
    def git(args):
        if fail:
            raise subprocess.CalledProcessError(1, "git")
        if args[0] == "rev-list":
            return " ".join(parents) + "\n"
        if args[0] == "diff":
            return "\n".join(changed) + "\n"
        if args[0] == "status":
            return "".join(f"?? {p}\n" for p in dirty)
        raise AssertionError(args)
    return git


class Plan(unittest.TestCase):
    def test_plan_matches_frozen_grid_and_limits(self):
        plan = D.load_plan()
        self.assertEqual(plan["design"], "exploratory_diagnostic")
        self.assertEqual([p["role"] for p in plan["points"]],
                         ["primary_threshold", "primary_threshold_contrast", "secondary", "secondary", "secondary"])
        self.assertFalse(plan["writes_calibrated_rates"])
        self.assertLessEqual(plan["watchdog_wall_s"] + plan["watchdog_grace_s"] + B.FINALIZATION_S, plan["cpu_cap_s"])
        self.assertLessEqual(plan["cpu_cap_s"], 600)
        for _, rm, rf, rn in D.GRID:
            self.assertLessEqual(max(rm, rf, rn), 30)
            self.assertGreater(plan["max_events_per_world"], 1.2 * 2000 * (rm + rf + rn) + 4000)

    def test_tampered_plan_refused(self):
        plan = json.load(open(D.PLAN_PATH))
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "plan.json")
            for mutate in (lambda x: x["points"][0].update(r_f=17), lambda x: x.update(world_indices=[0, 1, 2]),
                           lambda x: x.update(writes_calibrated_rates=True), lambda x: x.update(cpu_cap_s=900),
                           lambda x: x.update(design="confirmatory"), lambda x: x.update(artifact_cap_bytes=10 ** 7),
                           lambda x: x.update(max_events_per_world=10 ** 7), lambda x: x.update(max_poisson_lambda_exact=64),
                           lambda x: x["points"].append({"id": "D6", "r_mat": 0.1, "r_f": 64, "r_nonf": 64})):
                q = json.loads(json.dumps(plan))
                mutate(q)
                json.dump(q, open(p, "w"))
                with self.assertRaises(D.DiagnosticRefused):
                    D.load_plan(p)


class Authority(unittest.TestCase):
    def test_repository_has_no_diagnostic_gate_and_cli_refuses(self):
        from e001a import cli
        self.assertNotIn(D.DIAG_GATE, json.load(open(os.path.join(REPO, "harness", "STAGE_GATES.json"))))
        with self.assertRaises(D.DiagnosticRefused):
            D.require_authority(MANIFEST)
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(D.DiagnosticRefused):
                cli.main(["diagnose-p01", "--out", d])
            self.assertEqual(os.listdir(d), [])

    def test_exact_binding_accepted_and_every_mismatch_refused(self):
        with tempfile.TemporaryDirectory() as d:
            plan, g = D.require_authority(MANIFEST, gates_path=write_gates(d, gate_entry()), git=fake_git())
            self.assertEqual(g["diagnostic_review_id"], 123)
            for bad in (dict(open=False), dict(open="true"), dict(manifest_sha256="0" * 64), dict(manifest_sha256=""),
                        dict(code_sha256="0" * 64), dict(plan_sha256="0" * 64), dict(diagnostic_review_id=None),
                        dict(diagnostic_review_id=True), dict(authorized_by=RD.REVIEW_URL.format(124)),
                        dict(reviewed_head="abc"), dict(reviewed_head=None)):
                with self.assertRaises(D.DiagnosticRefused, msg=bad):
                    D.require_authority(MANIFEST, gates_path=write_gates(d, gate_entry(**bad)), git=fake_git())
            with self.assertRaises(D.DiagnosticRefused):
                D.require_authority(MANIFEST, gates_path=write_gates(d, None), git=fake_git())

    def test_exclusive_gates(self):
        with tempfile.TemporaryDirectory() as d:
            for other in ({"B_calibration": {"open": True, "manifest_sha256": MANIFEST["_sha256"]}},
                          {"C_dev_tuning": {"open": "yes"}}, {"X_new": {"open": True}}):
                with self.assertRaises(D.DiagnosticRefused, msg=other):
                    D.require_authority(MANIFEST, gates_path=write_gates(d, gate_entry(), **other), git=fake_git())
            p = write_gates(d, None, B_calibration=gate_entry())             # B gate is not diagnostic authority
            with self.assertRaises(D.DiagnosticRefused):
                D.require_authority(MANIFEST, gates_path=p, git=fake_git())

    def test_activation_commit_binding(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_gates(d, gate_entry())
            for git in (fake_git(parents=(ACT, "b" * 40)), fake_git(parents=(ACT,)), fake_git(parents=(ACT, HEAD, "c" * 40)),
                        fake_git(changed=(D.GATES_REL, "harness/e001a/diagnostic.py")), fake_git(changed=()),
                        fake_git(dirty=("harness/x.py",)), fake_git(fail=True)):
                with self.assertRaises(D.DiagnosticRefused):
                    D.require_authority(MANIFEST, gates_path=p, git=git)
            D.require_authority(MANIFEST, gates_path=p, git=fake_git(dirty=("harness/BUDGET_LEDGER.json.lock",)))

    def test_external_controls_preflight(self):
        plan = D.load_plan()
        base = {"E001A_WATCHDOG_WALL_S": "540", "E001A_WATCHDOG_GRACE_S": "5", "E001A_WATCHDOG_PID": "1"}
        for env in ({}, dict(base, E001A_WATCHDOG_WALL_S="600"), dict(base, E001A_WATCHDOG_GRACE_S="30"),
                    dict(base, E001A_WATCHDOG_WALL_S="x"), base):          # base: not the watchdog's child here
            with self.assertRaises(D.DiagnosticRefused, msg=env):
                D.diag_preflight(plan, env)


class SingleUseAndCaps(unittest.TestCase):
    def _run(self, d, p, cap=600, art=50_000, url=URL, rid="diag"):
        return D.DiagRun(MANIFEST, d, cap, art, url, ledger_path=p, run_id=rid)

    def test_single_use_authority_under_lock(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            sr = self._run(d, p)
            sr.close()
            e = B.Ledger(MANIFEST, p).entry("diag")
            self.assertEqual((e["cell"], e["authority"], e["stage"]), (D.LABEL, URL, "B_calibration"))
            B.Ledger(MANIFEST, p).charge_external("diag", e["cpu_internal"])
            n = len(B.Ledger(MANIFEST, p).d["entries"])
            for url, rid in ((URL, "replay"), (RD.REVIEW_URL.format(999), "other-auth-same-label")):
                with self.assertRaises(D.DiagnosticRefused):
                    self._run(d, p, url=url, rid=rid)
            self.assertEqual(len(B.Ledger(MANIFEST, p).d["entries"]), n)     # no entry created by a refusal
            B.StageRun(MANIFEST, "A_pilot_smoke", d, ledger_path=p, run_id="free").close()   # lock released

    def test_run_cap_stops_without_halting_b(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            with self.assertRaises(D.DiagnosticCapReached):
                with self._run(d, p, cap=1e-3) as sr:
                    self.assertLessEqual(sr.remaining(), 1e-3)
                    sr.check()
            led = B.Ledger(MANIFEST, p)
            self.assertEqual(led.d["halted"], {})
            self.assertEqual(led.entry("diag")["outcome"], "aborted")

    def test_local_artifact_cap_includes_failure_metadata(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            cap = D.FAILURE_META_RESERVE + D.CONTROL_RESERVE + 10_000
            with self.assertRaises(D.DiagnosticArtifactCap):
                with self._run(d, p, art=cap) as sr:
                    sr.write(os.path.join(d, "a.json"), b"x" * 6000)
                    sr.write(os.path.join(d, "b.json"), b"y" * 6000)          # 12,000 > 10,000 -> refused
            self.assertFalse(os.path.exists(os.path.join(d, "b.json")))
            self.assertLessEqual(sr.local_bytes, cap)
            meta = os.path.join(d, "B_calibration.INCOMPLETE.json")
            self.assertTrue(os.path.exists(meta))
            self.assertLessEqual(os.path.getsize(meta), D.FAILURE_META_RESERVE)
            self.assertEqual(B.Ledger(MANIFEST, p).d["halted"], {})

    def test_failure_metadata_bounded_for_huge_reason(self):
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            sr = self._run(d, p)
            try:
                sr.mark_incomplete("z" * 10 ** 6)
                self.assertLessEqual(os.path.getsize(os.path.join(d, "B_calibration.INCOMPLETE.json")),
                                     D.FAILURE_META_RESERVE)
            finally:
                sr.close()


class EventBound(unittest.TestCase):
    EVENTS = [(5 + i, "sup_upd", (1, "price", 10.0 + i)) for i in range(6)]

    def test_limit_aborts_before_exceeding_and_never_alters_events(self):
        it = Item(0, "T2_EXIST_ANY", {"k": 0})
        free = make_world({1: sup(0, 0, 10.0)}, items=[it], events=self.EVENTS)
        with D.event_limit(6):
            same = make_world({1: sup(0, 0, 10.0)}, items=[it], events=self.EVENTS)   # exactly at the limit
        self.assertEqual(same.log, free.log)
        self.assertEqual(same.sup[1].last(), free.sup[1].last())
        with D.event_limit(4):
            with self.assertRaises(EventLimitExceeded):
                make_world({1: sup(0, 0, 10.0)}, items=[it], events=self.EVENTS)
        w = make_world({1: sup(0, 0, 10.0)}, items=[it], events=self.EVENTS[:4])
        with D.event_limit(4):
            with self.assertRaises(EventLimitExceeded):
                w.apply(20, "sup_upd", (1, "price", 99.0))
        self.assertEqual(len(w.log), 4)
        self.assertNotEqual(w.sup[1].last()["price"], 99.0)                    # refused event not applied

    def test_limit_restored_and_default_none(self):
        self.assertIsNone(World.EVENT_LIMIT)
        with self.assertRaises(ValueError):
            with D.event_limit(3):
                self.assertEqual(World.EVENT_LIMIT, 3)
                raise ValueError
        self.assertIsNone(World.EVENT_LIMIT)

    def test_run_diagnostic_stops_during_generation(self):
        measured = []

        def gen(m, cell, split, i, salt, rates=None, base_cache=None):
            w = make_world({1: sup(0, 0, 10.0)}, items=[Item(0, "T2_EXIST_ANY", {"k": 0})])
            for t in range(1, 10 ** 6):                                          # unbounded generator
                w.apply(t, "sup_upd", (1, "notes", "n" * 16))
            return w

        def measure(w, m):
            measured.append(w)
            raise AssertionError("must not measure an over-limit world")
        plan = dict(D.load_plan(), max_events_per_world=50)
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            pts = {}
            with self.assertRaises(D.DiagnosticRefused):
                with D.DiagRun(MANIFEST, d, 600, 50_000, URL, ledger_path=p, run_id="e") as sr:
                    D.run_diagnostic(MANIFEST, sr, plan, pts, measure=measure, gen=gen)
        self.assertEqual(measured, [])
        self.assertIn("event_limit_world_0", pts["D1"]["incomplete"])
        self.assertIsNone(World.EVENT_LIMIT)


class Durability(unittest.TestCase):
    """Order 003-R9: per-world atomic progress; interruption keeps the last valid checkpoint."""

    class Killed(BaseException):            # stands in for an external SIGKILL/SIGTERM-style stop
        pass

    def _fakes(self, die_at=None, exc=None):
        n = [0]

        def gen(m, cell, split, i, salt, rates=None, base_cache=None):
            n[0] += 1
            if die_at is not None and n[0] == die_at:
                raise exc
            return ("w", i)

        def measure(w, m):
            return Summaries.world(w[1])
        return gen, measure

    def _progress(self, d):
        return json.load(open(os.path.join(d, D.PROGRESS_NAME)))

    def test_external_interruption_after_one_world_keeps_checkpoint(self):
        gen, measure = self._fakes(die_at=2, exc=self.Killed())
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            out = os.path.join(d, "out")
            with self.assertRaises(self.Killed):
                with D.DiagRun(MANIFEST, out, 600, 1_000_000, URL, ledger_path=p, run_id="k") as sr:
                    D.run_diagnostic(MANIFEST, sr, D.load_plan(), {}, measure=measure, gen=gen)
            prog = self._progress(out)
            self.assertEqual(prog["status"], "in_progress_checkpoint")
            self.assertEqual(prog["last_completed"], {"point": "D1", "world_index": 0})
            self.assertEqual(len(prog["points"]["D1"]["worlds"]), 1)
            self.assertEqual(prog["points"]["D1"]["worlds"][0]["totals"]["intervals"], 100)
            self.assertTrue(prog["points"]["D1"]["incomplete"])
            self.assertFalse(os.path.exists(os.path.join(out, D.RESULT_NAME)))     # distinguishes termination
            self.assertFalse(os.path.exists(os.path.join(out, D.PROGRESS_NAME + ".tmp")))
            s = D.summarize(prog["points"])
            self.assertEqual(s["diagnostic_thresholds"]["E1_p_immaterial_D1_ge_0.40"], "not_evaluated")
            led = B.Ledger(MANIFEST, p)
            e = led.entry("k")
            self.assertGreaterEqual(e["bytes"], D.CONTROL_RESERVE + os.path.getsize(os.path.join(out, D.PROGRESS_NAME)))

    def test_artifact_and_budget_exceptions_keep_checkpoint(self):
        for exc in (D.DiagnosticArtifactCap("x"), B.BudgetExceeded("child budget")):
            gen, measure = self._fakes(die_at=3, exc=exc)
            with tempfile.TemporaryDirectory() as d:
                p = tl(MANIFEST, d)
                out = os.path.join(d, "out")
                with self.assertRaises(type(exc)):
                    with D.DiagRun(MANIFEST, out, 600, 1_000_000, URL, ledger_path=p, run_id="x") as sr:
                        D.run_diagnostic(MANIFEST, sr, D.load_plan(), {}, measure=measure, gen=gen)
                prog = self._progress(out)
                self.assertEqual(prog["last_completed"], {"point": "D1", "world_index": 1})
                self.assertEqual(len(prog["points"]["D1"]["worlds"]), 2)

    def test_progress_bounded_by_local_cap_and_accounted(self):
        gen, measure = self._fakes()
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            out = os.path.join(d, "out")
            small = D.FAILURE_META_RESERVE + D.CONTROL_RESERVE + 3000            # room for ~2 checkpoints only
            with self.assertRaises(D.DiagnosticArtifactCap):
                with D.DiagRun(MANIFEST, out, 600, small, URL, ledger_path=p, run_id="c") as sr:
                    D.run_diagnostic(MANIFEST, sr, D.load_plan(), {}, measure=measure, gen=gen)
            self.assertLessEqual(sr.local_bytes, small)
            self.assertTrue(os.path.exists(os.path.join(out, D.PROGRESS_NAME)))  # last valid checkpoint kept
            json.load(open(os.path.join(out, D.PROGRESS_NAME)))                 # never torn

    def test_complete_run_progress_marks_points_complete(self):
        gen, measure = self._fakes()
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            out = os.path.join(d, "out")
            pts = {}
            with D.DiagRun(MANIFEST, out, 600, 1_000_000, URL, ledger_path=p, run_id="ok") as sr:
                D.run_diagnostic(MANIFEST, sr, D.load_plan(), pts, measure=measure, gen=gen)
            prog = self._progress(out)
            self.assertEqual(prog["last_completed"], {"point": "D5", "world_index": 4})
            self.assertTrue(all(prog["points"][pid]["incomplete"] is None for pid in prog["points"]))


class FreshOutputAndPreflightOrder(unittest.TestCase):
    def test_fresh_output_directory(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(D.check_out_dir(os.path.join(d, "new")))
            ok = os.path.join(d, "ok")
            os.makedirs(os.path.join(ok, D.CONTROLS_DIR))
            open(os.path.join(ok, D.CONTROLS_DIR, D.WATCHDOG_REPORT + ".runid"), "w").close()
            self.assertTrue(D.check_out_dir(ok))
            for extra in (("x.json",), (D.CONTROLS_DIR, "other.txt")):
                bad = os.path.join(d, "bad" + str(len(extra)))
                os.makedirs(os.path.join(bad, D.CONTROLS_DIR))
                open(os.path.join(bad, *extra), "w").close()
                with self.assertRaises(D.DiagnosticRefused):
                    D.check_out_dir(bad)

    def test_preflight_refusals_create_no_ledger_entry(self):
        plan = D.load_plan()
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            out = os.path.join(d, "out")
            before = open(p, "rb").read()
            good_rf = os.path.join(out, D.CONTROLS_DIR, D.WATCHDOG_REPORT + ".runid")
            base = {"E001A_WATCHDOG_WALL_S": "540", "E001A_WATCHDOG_GRACE_S": "5", "E001A_WATCHDOG_PID": "1",
                    "E001A_RUN_ID_FILE": good_rf}
            for env in ({}, dict(base, E001A_RUN_ID_FILE=os.path.join(d, "elsewhere.runid")),
                        dict(base, E001A_WATCHDOG_WALL_S="600"), base):   # base: not the watchdog's child here
                with self.assertRaises(D.DiagnosticRefused, msg=env):
                    D.preflight_before_entry(plan, out, MANIFEST, p, env=env)
            self.assertEqual(open(p, "rb").read(), before)                      # ledger untouched
            self.assertFalse(os.path.exists(out))

    def test_cli_runs_preflight_before_ledger_entry(self):
        import inspect
        from e001a import cli
        src = inspect.getsource(cli.cmd_diagnose_p01)
        self.assertLess(src.index("preflight_before_entry"), src.index("DiagRun("))


class Summaries(unittest.TestCase):
    @staticmethod
    def world(i, mat=5, imm=42, n=100):
        return {"totals": {"intervals": n, "material": mat, "immaterial": imm, "requests": 120, "answerable": 90,
                           "reuse_opportunity": 40}, "strata": {}, "events": 10, "world_index": i}

    def test_empty_points_no_crash_not_evaluated(self):
        s = D.summarize({})
        self.assertEqual(set(s["diagnostic_thresholds"].values()), {"not_evaluated"})
        self.assertFalse(s["per_point"]["D1"]["evaluated"])
        self.assertIsNone(s["per_point"]["D1"]["p_immaterial"]["ratio_of_totals"])
        s = D.summarize({"D1": {"rates": {}, "worlds": [], "incomplete": "stopped_before_or_during_world_0"}})
        self.assertEqual(s["diagnostic_thresholds"]["E1_p_immaterial_D1_ge_0.40"], "not_evaluated")
        self.assertIsNone(s["per_point"]["D1"]["p_immaterial"]["world"]["mean"])

    def test_partial_point_keeps_raw_counts_and_is_not_supported_claim(self):
        pts = {"D1": {"rates": {}, "worlds": [self.world(0, imm=90), self.world(1, imm=90)],
                      "incomplete": "stopped_before_or_during_world_2"}}
        s = D.summarize(pts)
        row = s["per_point"]["D1"]
        self.assertFalse(row["complete"])
        self.assertEqual(row["totals"], {"intervals": 200, "material": 10, "immaterial": 180})
        self.assertEqual(row["p_immaterial"]["ratio_of_totals"], 0.9)
        self.assertEqual(s["diagnostic_thresholds"]["E1_p_immaterial_D1_ge_0.40"], "not_evaluated")

    def test_complete_points_ratio_and_world_mean_and_joint_bands(self):
        pts = {pid: {"rates": {}, "worlds": [self.world(i, mat=5, imm=42 + i, n=100) for i in D.WORLD_INDICES],
                     "incomplete": None} for pid, *_ in D.GRID}
        s = D.summarize(pts)
        row = s["per_point"]["D1"]
        self.assertTrue(row["complete"])
        self.assertAlmostEqual(row["p_immaterial"]["ratio_of_totals"], 0.44)
        self.assertAlmostEqual(row["p_immaterial"]["world"]["mean"], 0.44)
        self.assertEqual(row["joint_band_ratio_of_totals"], {"p_material": True, "p_immaterial": True})
        self.assertEqual(s["diagnostic_thresholds"]["E1_p_immaterial_D1_ge_0.40"], "supported")
        self.assertIn("contrast", s["limits"])
        self.assertIn("no amendment eligibility", s["limits"])

    def test_zero_denominator_world_blocks_classification(self):
        worlds = [self.world(i, mat=5, imm=45, n=100) for i in D.WORLD_INDICES]
        worlds[3] = self.world(3, mat=0, imm=0, n=0)                            # zero intervals in one world
        pts = {pid: {"rates": {}, "worlds": [dict(w) for w in worlds], "incomplete": None} for pid, *_ in D.GRID}
        s = D.summarize(pts)
        row = s["per_point"]["D1"]
        self.assertFalse(row["complete"])
        self.assertEqual(row["zero_interval_worlds"], [3])
        self.assertEqual(row["p_immaterial"]["world"]["n"], 4)
        self.assertEqual(set(s["diagnostic_thresholds"].values()), {"not_evaluated"})

    def test_classify(self):
        self.assertEqual(D.classify({"ci95": [0.41, 0.45]}, 0.40, "ge"), "supported")
        self.assertEqual(D.classify({"ci95": [0.30, 0.39]}, 0.40, "ge"), "not_supported")
        self.assertEqual(D.classify({"ci95": [0.35, 0.45]}, 0.40, "ge"), "inconclusive")
        self.assertEqual(D.classify({"ci95": [0.03, 0.05]}, 0.06, "le"), "supported")
        self.assertEqual(D.classify({"ci95": [0.07, 0.09]}, 0.06, "le"), "not_supported")
        self.assertEqual(D.classify({"ci95": None}, 0.06, "le"), "not_evaluated")
        self.assertEqual(D.classify({"ci95": [0.41, 0.45]}, 0.40, "ge", complete=False), "not_evaluated")


class FakeRun(unittest.TestCase):
    def test_visits_exactly_the_grid_in_order(self):
        calls = []

        def gen(m, cell, split, i, salt, rates=None, base_cache=None):
            self.assertIsNotNone(World.EVENT_LIMIT)                              # bound active during generation
            calls.append((cell, split, i, salt, dict(rates)))
            return ("w", i)

        def measure(w, m):
            return Summaries.world(w[1])
        with tempfile.TemporaryDirectory() as d:
            p = tl(MANIFEST, d)
            pts = {}
            with D.DiagRun(MANIFEST, d, 600, 50_000, URL, ledger_path=p, run_id="f") as sr:
                D.run_diagnostic(MANIFEST, sr, D.load_plan(), pts, measure=measure, gen=gen)
        self.assertEqual(calls, [("P01", "dev", i, "dev-public", {"r_mat": rm, "r_f": rf, "r_nonf": rn})
                                 for _, rm, rf, rn in D.GRID for i in D.WORLD_INDICES])
        self.assertTrue(all(pts[pid]["incomplete"] is None for pid in pts))

    def test_never_writes_manifest_or_calibrated_rates(self):
        import inspect
        src = inspect.getsource(D)
        self.assertNotIn("DEFAULT_PATH", src)
        import re
        self.assertIsNone(re.search(r"\[\s*[\"']calibrated_rates[\"']\s*\]\s*=", src))     # never assigned
        self.assertNotIn("yaml", src)


class MeasureEquivalence(unittest.TestCase):
    def test_strata_totals_equal_measure_full_on_micro_world(self):
        t1 = Item(0, "T1_EXIST_POINT", {"k": 0, "w": 2})
        t2 = Item(1, "T2_EXIST_ANY", {"k": 0})
        w = make_world({1: sup(0, 0, 10.0), 2: sup(0, 0, 20.0), 3: sup(0, 1, 30.0)}, items=[t1, t2],
                       requests=[(10, 0, "p0"), (12, 1, "p0"), (30, 0, "p0"), (31, 1, "p0"), (50, 0, "p0"),
                                 (52, 1, "p0"), (70, 1, "p0")],
                       events=[(20, "sup_upd", (2, "notes", "x" * 16)), (21, "sup_upd", (1, "eligible", False)),
                               (40, "sup_upd", (2, "eligible", False)), (60, "sup_upd", (3, "price", 5.0))])
        ref = C.measure_full(w, MANIFEST)
        got = D.measure_strata(w, MANIFEST)
        for k in ("intervals", "material", "immaterial", "requests", "answerable", "reuse_opportunity"):
            self.assertEqual(got["totals"][k], ref[k], k)
        self.assertGreater(ref["immaterial"], 0)
        self.assertGreater(ref["material"], 0)
        for field in ("intervals", "material", "immaterial"):
            for pre in ("template:", "popularity:"):
                self.assertEqual(sum(v[field] for k, v in got["strata"].items() if k.startswith(pre)),
                                 got["totals"][field])


if __name__ == "__main__":
    unittest.main()
