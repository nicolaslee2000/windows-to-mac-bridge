import csv
import math
import tempfile
import unittest
from pathlib import Path

from apps.amesim.example_plot import render
from apps.amesim.examples import CASES, read, validate

CASE = {case[0]: case for case in CASES}
STEMS = [f"sofc_{t}" for t in (700, 750, 800)] + ["cylinder", "hydraulic", "exchanger"]


def rows_for(name, temp=None, scale=1.5):
    _, _, _, _, count, stop = CASE[name]
    out = []
    for i in range(count):
        t = stop * i / (count - 1)
        if temp is None:
            out.append((t, 1.0 + 0.1 * i))
        else:
            cur, cell = scale * i, 1.0 - 0.0004 * i
            out.append((t, temp, cur, 14 * cell, cell, 2.5 * cur))
    return out


def tweak(rows, i, j, value):
    rows = list(rows)
    rows[i] = rows[i][:j] + (value,) + rows[i][j + 1:]
    return rows


def write(folder, stem, rows, case=None, header=None):
    case = case or stem.split("_")[0]
    header = header or ["time", *(f for f, _, _ in CASE[case][3])]
    with open(Path(folder) / f"{stem}.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows(rows)


def write_all(folder):
    for stem in STEMS:
        temp = int(stem[5:]) if stem.startswith("sofc_") else None
        write(folder, stem, rows_for(stem.split("_")[0], temp))


class Api:
    ame_parvar_all = "all"

    def __init__(self, variables):
        self.v = variables  # obj -> (is_variable, saved, description, unit, {dataset: values})

    def AMECreateParVarIteration(self, alias, flag):
        return list(self.v)

    def AMEIsVariable(self, obj):
        return self.v[obj][0]

    def AMEIsSavedVariable(self, obj):
        return self.v[obj][1]

    def AMEGetVariableInfos(self, obj):
        return ("name", "index", *self.v[obj][2:4])

    def AMEGetVariableValues(self, obj, dataset=""):
        return self.v[obj][4][dataset]


class ValidateTests(unittest.TestCase):
    def test_accepts_good_grid(self):
        validate(rows_for("hydraulic"), 401, 4)

    def test_rejects_bad_count_grid_and_flat_signal(self):
        rows = rows_for("hydraulic")
        with self.assertRaisesRegex(ValueError, "Expected 401"):
            validate(rows[:-1], 401, 4)
        with self.assertRaisesRegex(ValueError, "time grid"):
            validate(tweak(rows, 10, 0, rows[10][0] + 0.01), 401, 4)
        with self.assertRaisesRegex(ValueError, "changing"):
            validate([(t, 1.0) for t, _ in rows], 401, 4)

    def test_rejects_nonfinite(self):
        rows = rows_for("hydraulic")
        for bad in (math.nan, math.inf):
            with self.assertRaisesRegex(ValueError, "Nonfinite"):
                validate(tweak(rows, 7, 1, bad), 401, 4)

    def test_published_14_cell_stack(self):
        rows = rows_for("sofc", 750)
        validate(rows, 1001, 1000, 750)
        for col, bad in ((1, 700.0), (3, rows[5][3] + 1), (5, rows[5][5] * 2)):
            with self.assertRaisesRegex(ValueError, "SOFC"):
                validate(tweak(rows, 5, col, bad), 1001, 1000, 750)
        with self.assertRaisesRegex(ValueError, "SOFC"):
            validate(rows, 1001, 1000, 700)


class ReadTests(unittest.TestCase):
    signals = (("a", "desc A", "degC"), ("b", "desc B", "bar"))

    def api(self, extra=None):
        v = {1: (True, True, "desc A", "degC", {"": [(0.0, 1.0), (1.0, 2.0)],
                                                "1": [(0.0, 5.0), (1.0, 6.0)],
                                                "2": [(0.0, 7.0), (1.0, 8.0)]}),
             2: (True, True, "desc B", "bar", {"": [(0.0, 10.0), (1.0, 20.0)],
                                               "1": [(0.0, 11.0), (1.0, 21.0)],
                                               "2": [(0.0, 12.0), (1.0, 22.0)]}),
             3: (True, True, "desc A", "K", {"": [(0.0, -1.0), (1.0, -1.0)]}),
             4: (True, False, "desc A", "degC", {"": [(0.0, -2.0), (1.0, -2.0)]}),
             5: (False, True, "desc A", "degC", {})}
        v.update(extra or {})
        return Api(v)

    def test_reads_aliases_and_datasets(self):
        api = self.api()
        self.assertEqual(read(api, "alias", self.signals, ""), [(0.0, 1.0, 10.0), (1.0, 2.0, 20.0)])
        self.assertEqual(read(api, "alias", self.signals, "2"), [(0.0, 7.0, 12.0), (1.0, 8.0, 22.0)])

    def test_rejects_bad_units_missing_and_ambiguous(self):
        with self.assertRaisesRegex(ValueError, "Missing"):
            read(self.api(), "alias", (("a", "desc A", "bar"),), "")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            read(self.api({6: (True, True, "desc A", "degC", {"": [(0.0, 9.0), (1.0, 9.0)]})}),
                 "alias", self.signals, "")

    def test_rejects_mismatched_grids(self):
        api = self.api({2: (True, True, "desc B", "bar", {"": [(0.0, 1.0), (2.0, 2.0)]})})
        with self.assertRaisesRegex(ValueError, "grids differ"):
            read(api, "alias", self.signals, "")


class RenderTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        write_all(self.dir)

    def test_html_links_sources(self):
        page = render(self.dir)
        for stem in STEMS:
            self.assertIn(f'<a href="{stem}.csv">{stem}.csv</a>', page)
        self.assertIn('<svg id="plot"', page)
        self.assertEqual(page.count("<polyline"), 3)

    def test_rejects_bad_length_header_and_record(self):
        write(self.dir, "cylinder", rows_for("cylinder")[:-1])
        with self.assertRaisesRegex(ValueError, "Expected 2001"):
            render(self.dir)
        write(self.dir, "cylinder", rows_for("cylinder"), header=["time", "temp"])
        with self.assertRaisesRegex(ValueError, "columns"):
            render(self.dir)
        write(self.dir, "cylinder", rows_for("cylinder")[:5] + [(1.0,)] + rows_for("cylinder")[6:])
        with self.assertRaisesRegex(ValueError, "Incomplete"):
            render(self.dir)

    def test_rejects_invalid_range(self):
        write(self.dir, "sofc_700", rows_for("sofc", 700, scale=100), case="sofc")
        with self.assertRaisesRegex(ValueError, "plot range"):
            render(self.dir)


if __name__ == "__main__":
    unittest.main()
