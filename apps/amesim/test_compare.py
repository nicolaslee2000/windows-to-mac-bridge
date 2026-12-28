import tempfile
import unittest
from pathlib import Path

from apps.amesim.compare import compare

H = "time,pressure,flow\n"
BASE = H + "0,1.0,10\n1,2.0,20\n2,3.0,30\n"
TOL = {"pressure": (0.01, 0.001), "flow": (0.5, 0.0)}
OK = {"max_abs": 0.0, "failed": 0, "first_failure_time": None}


class CompareTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def run_compare(self, ref, cand, tol=TOL):
        paths = []
        for name, text in (("ref.csv", ref), ("cand.csv", cand)):
            p = self.dir / name
            p.write_text(text, encoding="utf-8")
            paths.append(p)
        return compare(paths[0], paths[1], tol)

    def test_identical_passes(self):
        res = self.run_compare(BASE, BASE)
        self.assertEqual(res, {"passed": True, "samples": 3,
                               "signals": {"pressure": OK, "flow": OK}})

    def test_boundary_is_inclusive(self):
        res = self.run_compare(BASE, H + "0,1.0,10.5\n1,2.0,20\n2,3.0,30\n")
        self.assertTrue(res["passed"])
        self.assertEqual(res["signals"]["flow"]["max_abs"], 0.5)

    def test_failures_reported_per_signal(self):
        res = self.run_compare(BASE, H + "0,1.0,10\n1,2.5,20\n2,3.0,31\n")
        self.assertFalse(res["passed"])
        self.assertEqual(res["signals"]["pressure"],
                         {"max_abs": 0.5, "failed": 1, "first_failure_time": 1.0})
        self.assertEqual(res["signals"]["flow"],
                         {"max_abs": 1.0, "failed": 1, "first_failure_time": 2.0})

    def test_relative_tolerance_scales_with_reference(self):
        tol = {"x": (0, 0.5)}
        ref = "time,x\n0,10\n1,10\n"
        self.assertTrue(self.run_compare(ref, "time,x\n0,15\n1,15\n", tol)["passed"])
        res = self.run_compare(ref, "time,x\n0,15\n1,15.5\n", tol)
        self.assertEqual(res["signals"]["x"]["first_failure_time"], 1.0)

    def test_bad_data_raises(self):
        cases = {
            "grid differs": (BASE, H + "0,1,10\n1,2,20\n2.5,3,30\n"),
            "truncated": (BASE, H + "0,1,10\n1,2,20\n"),
            "extra row": (BASE, BASE + "3,4,40\n"),
            "column order": (BASE, "time,flow,pressure\n0,10,1\n1,20,2\n2,30,3\n"),
            "missing signal": (BASE, "time,pressure\n0,1\n1,2\n2,3\n"),
            "duplicate column": ("time,pressure,pressure\n0,1,1\n1,2,2\n",) * 2,
            "nan": (BASE, H + "0,nan,10\n1,2,20\n2,3,30\n"),
            "inf": (BASE, H + "0,1,inf\n1,2,20\n2,3,30\n"),
            "empty cell": (BASE, H + "0,,10\n1,2,20\n2,3,30\n"),
            "text cell": (BASE, H + "0,abc,10\n1,2,20\n2,3,30\n"),
            "short row": (BASE, H + "0,1\n1,2,20\n2,3,30\n"),
            "blank line": (BASE, BASE + "\n"),
            "single sample": (H + "0,1,10\n",) * 2,
            "decreasing time": (H + "1,1,10\n0,2,20\n",) * 2,
            "duplicate time": (H + "0,1,10\n0,2,20\n",) * 2,
            "empty file": ("", ""),
            "no time first": ("pressure,time\n1,0\n2,1\n",) * 2,
            "no signals": ("time\n0\n1\n",) * 2,
            "diff overflow": ("time,pressure,flow\n0,1e308,0\n1,1e308,0\n",
                              "time,pressure,flow\n0,-1e308,0\n1,-1e308,0\n"),
        }
        for label, (ref, cand) in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                self.run_compare(ref, cand)

    def test_bad_tolerances_raise(self):
        cases = {
            "missing": {"pressure": (0.01, 0.001)},
            "extra": {**TOL, "time": (0, 0)},
            "negative": {**TOL, "flow": (-1, 0)},
            "nan": {**TOL, "flow": (float("nan"), 0)},
            "inf": {**TOL, "flow": (0, float("inf"))},
            "bool": {**TOL, "flow": (True, 0)},
            "string": {**TOL, "flow": ("1", 0)},
            "wrong length": {**TOL, "flow": (1,)},
            "scalar": {**TOL, "flow": 1.0},
            "limit overflow": {**TOL, "flow": (1e308, 1e308)},
        }
        big = H + "0,1,1e308\n1,2,1e308\n"
        for label, tol in cases.items():
            with self.subTest(label), self.assertRaises(ValueError):
                self.run_compare(big if label == "limit overflow" else BASE,
                                 big if label == "limit overflow" else BASE, tol)


if __name__ == "__main__":
    unittest.main()
