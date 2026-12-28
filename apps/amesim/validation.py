"""Independent check of the Simcenter Amesim 2604 SimpleMassSpring example."""
import csv
import json
import math
from pathlib import Path

from framework.core import BridgeError, atomic_bytes
from apps.amesim.compare import compare

LIMIT_M = 1e-8
CASES = (("default", 100, 0.1, 1e-5), ("base", 100, 1/128, 1e-11), ("lighter", 25, 1/128, 1e-11))


def displacement(t, mass):
    """Undamped, stationary mass driven by a 1 N, 1 Hz sine and a 100 kN/m spring."""
    omega = math.tau
    natural = math.sqrt(100000.0 / mass)
    return (math.sin(omega * t) - omega / natural * math.sin(natural * t)) / (100000 - mass * omega**2)


def evaluate(directory):
    """Use every measured timestamp. Reject partial data even if the residual is small."""
    directory = Path(directory)
    records = json.loads((directory / "records.json").read_text(encoding="utf-8"))
    if not isinstance(records, list) or len(records) != len(CASES):
        raise BridgeError("Expected three solver runs.")
    series = []
    for record, (label, mass, dt, tol) in zip(records, CASES):
        count = round(10 / dt) + 1
        if not isinstance(record, dict) or record.get("reopened") is not True or any(
                record.get(key) != value for key, value in
                (("case", label), ("mass_kg", mass), ("interval_s", dt), ("samples", count),
                 ("tolerance", tol))):
            raise BridgeError(f"{label} has unexpected settings or failed to reopen.")
        if any(type(record.get(key)) not in (int, float) or not math.isfinite(record[key])
               or record[key] < 0 for key in ("compile_s", "solve_s")):
            raise BridgeError("Missing or invalid timing data.")
        candidate = directory / (label + ".csv")
        with candidate.open(newline="") as stream:
            reader = csv.reader(stream)
            if next(reader, None) != ["time", "x_m"]:
                raise BridgeError(f"Unexpected columns for {label}.")
            values = [(float(t), float(y)) for t, y in reader]
        if len(values) != count or any(not math.isfinite(y) or not math.isfinite(t)
                                       or abs(t - i * dt) > 1e-9 for i, (t, y) in enumerate(values)):
            raise BridgeError(f"{label} requires a complete and finite 0 to 10 s trace.")
        rows = [[t, y, displacement(t, mass)] for t, y in values]
        reference = directory / (label + "-analytical.csv")
        body = "time,x_m\n" + "".join(f"{t!r},{expected!r}\n" for t, _, expected in rows)
        atomic_bytes(reference, body.encode("ascii"))
        report = compare(reference, candidate, {"x_m": (LIMIT_M, 0)})
        series.append(dict(record, max_abs_m=report["signals"]["x_m"]["max_abs"],
                           passed=report["passed"], rows=rows))
    return series


def summarize(series):
    """The factory settings are an observation. Both precise runs must pass."""
    for item in series:
        print(f"{item['case']}  {item['mass_kg']} kg  {item['samples']} samples  "
              f"max error {item['max_abs_m'] * 1e9:.3f} nm  "
              f"{'within' if item['passed'] else 'outside'} the 10 nm test limit")
    if len(series) != 3 or not all(item["passed"] for item in series[1:]):
        raise BridgeError("One of the two high-accuracy checks failed.")
