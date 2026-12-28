# apps/amesim/test_validation.py
import json
import math
import re
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from apps.amesim.plot import render
from apps.amesim.validation import CASES, LIMIT_M, displacement, evaluate, summarize
from framework.core import BridgeError


def make_run(root, offsets=None, mutate=None):
    """Write a synthetic solver output folder that matches the closed form."""
    offsets = offsets or {}
    records = []
    for label, mass, dt, tol in CASES:
        count = round(10 / dt) + 1
        with (root / f"{label}.csv").open("w", newline="") as out:
            out.write("time,x_m\n")
            for i in range(count):
                t = i * dt
                out.write(f"{t!r},{displacement(t, mass) + offsets.get(label, 0.0)!r}\n")
        records.append(dict(case=label, mass_kg=mass, interval_s=dt, samples=count,
                            tolerance=tol, reopened=True, compile_s=1.0, solve_s=0.5))
    if mutate:
        mutate(records)
    (root / "records.json").write_text(json.dumps(records), encoding="utf-8")


def edit_csv(path, change):
    lines = path.read_text().splitlines()
    change(lines)
    path.write_text("\n".join(lines) + "\n")


def item(case, passed):
    return dict(case=case, mass_kg=100, samples=3, max_abs_m=1e-9, passed=passed)


class ClosedFormTests(unittest.TestCase):
    def test_known_time(self):
        t, m = 0.25, 100.0
        natural = math.sqrt(1e5 / m)
        expected = (1.0 - 2 * math.pi / natural * math.sin(natural * t)) / (1e5 - m * (2 * math.pi) ** 2)
        self.assertAlmostEqual(displacement(t, m), expected, places=15)

    def test_zero_state(self):
        for mass in (25, 100):
            self.assertEqual(displacement(0.0, mass), 0.0)
            h = 1e-4  # initial velocity is also zero
            self.assertLess(abs(displacement(h, mass) / h), 1e-9)

    def test_satisfies_equation_of_motion(self):
        h = 1e-4
        for mass in (25, 100):
            for t in (0.3, 1.7, 6.1):
                accel = (displacement(t + h, mass) - 2 * displacement(t, mass)
                         + displacement(t - h, mass)) / h**2
                residual = mass * accel + 1e5 * displacement(t, mass) - math.sin(math.tau * t)
                self.assertLess(abs(residual), 1e-4)


class EvaluateTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_full_grid_succeeds(self):
        make_run(self.root)
        series = evaluate(self.root)
        self.assertEqual([s["case"] for s in series], [c[0] for c in CASES])
        for s in series:
            self.assertTrue(s["passed"])
            self.assertLess(s["max_abs_m"], LIMIT_M)
            self.assertEqual(len(s["rows"]), s["samples"])
            self.assertEqual(s["rows"][0][:2], [0.0, 0.0])

    def test_rejects_bad_records(self):
        cases = {
            "missing marker": lambda r: r[0].pop("reopened"),
            "not reopened": lambda r: r[1].update(reopened=False),
            "mass mismatch": lambda r: r[2].update(mass_kg=26),
            "interval mismatch": lambda r: r[1].update(interval_s=0.01),
            "tolerance mismatch": lambda r: r[1].update(tolerance=1e-6),
            "sample mismatch": lambda r: r[0].update(samples=5),
            "negative timing": lambda r: r[0].update(solve_s=-1.0),
            "nan timing": lambda r: r[0].update(compile_s=float("nan")),
            "missing timing": lambda r: r[0].pop("compile_s"),
            "too few runs": lambda r: r.pop(),
        }
        for name, mutate in cases.items():
            with self.subTest(name), TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_run(root, mutate=mutate)
                with self.assertRaises(BridgeError):
                    evaluate(root)

    def test_rejects_bad_traces(self):
        def shift_time(lines):
            t, y = lines[4].split(",")
            lines[4] = f"{float(t) + 1e-3!r},{y}"

        edits = {
            "header": lambda L: L.__setitem__(0, "t,x"),
            "truncated": lambda L: L.pop(),
            "extra row": lambda L: L.append("11.0,0.0"),
            "nan value": lambda L: L.__setitem__(-1, L[-1].split(",")[0] + ",nan"),
            "inf value": lambda L: L.__setitem__(3, L[3].split(",")[0] + ",inf"),
            "time grid": shift_time,
        }
        for name, change in edits.items():
            with self.subTest(name), TemporaryDirectory() as tmp:
                root = Path(tmp)
                make_run(root)
                edit_csv(root / "base.csv", change)
                with self.assertRaises(BridgeError):
                    evaluate(root)

    def test_rejects_unreadable_files(self):
        with self.subTest("non-numeric cell"):
            make_run(self.root)
            edit_csv(self.root / "lighter.csv", lambda L: L.__setitem__(2, L[2].split(",")[0] + ",abc"))
            with self.assertRaises(ValueError):
                evaluate(self.root)
        with self.subTest("missing csv"), TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_run(root)
            (root / "lighter.csv").unlink()
            with self.assertRaises(OSError):
                evaluate(root)
        with self.subTest("malformed json"), TemporaryDirectory() as tmp:
            root = Path(tmp)
            make_run(root)
            (root / "records.json").write_text("{")
            with self.assertRaises(ValueError):
                evaluate(root)
        with self.subTest("missing records"), TemporaryDirectory() as tmp:
            with self.assertRaises(OSError):
                evaluate(Path(tmp))

    def test_does_not_touch_source_traces(self):
        make_run(self.root)
        before = {c[0]: (self.root / f"{c[0]}.csv").read_bytes() for c in CASES}
        evaluate(self.root)
        for label, data in before.items():
            self.assertEqual((self.root / f"{label}.csv").read_bytes(), data)


class SummarizeTests(unittest.TestCase):
    def run_summary(self, series):
        with redirect_stdout(StringIO()):
            summarize(series)

    def test_high_residual_is_rejected(self):
        with TemporaryDirectory() as tmp:
            make_run(Path(tmp), offsets={"base": 1e-6})
            series = evaluate(Path(tmp))
        self.assertFalse(series[1]["passed"])
        with self.assertRaises(BridgeError):
            self.run_summary(series)

    def test_default_is_baseline_only(self):
        with TemporaryDirectory() as tmp:
            make_run(Path(tmp), offsets={"default": 1e-6})
            series = evaluate(Path(tmp))
        self.assertFalse(series[0]["passed"])
        self.run_summary(series)  # must not raise

    def test_each_precise_run_matters(self):
        for failing in ("base", "lighter"):
            with self.subTest(failing):
                series = [item("default", True), item("base", failing != "base"),
                          item("lighter", failing != "lighter")]
                with self.assertRaises(BridgeError):
                    self.run_summary(series)

    def test_wrong_run_count(self):
        with self.assertRaises(BridgeError):
            self.run_summary([item("base", True), item("lighter", True)])


class ReportTests(unittest.TestCase):
    def test_html_is_self_contained(self):
        with TemporaryDirectory() as tmp:
            make_run(root := Path(tmp))
            html = render(evaluate(root))
        self.assertIsInstance(html, str)
        self.assertTrue(html.strip())
        urls = re.findall(r"(?:https?:)?//[^\s\"'<>)]+", html, re.I)
        urls = [u for u in urls if "www.w3.org" not in u]  # inline SVG namespace is not fetched
        self.assertEqual(urls, [])
        self.assertIsNone(re.search(r"<link\b|<script[^>]+\bsrc=|@import|<iframe", html, re.I))


if __name__ == "__main__":
    unittest.main()
