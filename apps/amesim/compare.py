"""Strict numerical comparison of two simulation CSV result files."""
import csv
import math
from pathlib import Path


def _num(cell, where):
    try:
        if "_" in cell:
            raise ValueError
        x = float(cell)
    except ValueError:
        raise ValueError(f"{where}: non-numeric cell {cell!r}") from None
    if not math.isfinite(x):
        raise ValueError(f"{where}: non-finite cell {cell!r}")
    return x


def _load(path):
    """Return (header, columns) where columns[i] is the list for header[i]."""
    with open(path, newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    if not rows or rows[0][:1] != ["time"]:
        raise ValueError(f"{path}: first column must be 'time'")
    header = rows[0]
    if "" in header or len(set(header)) != len(header):
        raise ValueError(f"{path}: empty or duplicate column name")
    cols = [[] for _ in header]
    for n, row in enumerate(rows[1:], 2):
        if len(row) != len(header):
            raise ValueError(f"{path}:{n}: expected {len(header)} cells, got {len(row)}")
        for col, cell in zip(cols, row):
            col.append(_num(cell, f"{path}:{n}"))
    time = cols[0]
    if len(time) < 2 or any(a >= b for a, b in zip(time, time[1:])):
        raise ValueError(f"{path}: need >= 2 strictly increasing time samples")
    return header, cols


def _check_tolerances(tolerances, names):
    if set(tolerances) != set(names):
        raise ValueError("tolerances must name exactly the non-time signals")
    out = {}
    for name in names:
        try:
            atol, rtol = tolerances[name]
        except (TypeError, ValueError):
            raise ValueError(f"{name}: tolerance must be (atol, rtol)") from None
        for v in (atol, rtol):
            if isinstance(v, bool) or not isinstance(v, (int, float)) \
                    or not math.isfinite(v) or v < 0:
                raise ValueError(f"{name}: tolerances must be finite and >= 0")
        out[name] = (float(atol), float(rtol))
    return out


def compare(reference: Path, candidate: Path, tolerances: dict) -> dict:
    """Compare candidate to reference sample by sample; never interpolates.

    A sample fails when |cand - ref| > atol + rtol * |ref|. Raises ValueError
    for malformed data, mismatched layout or time grids, or arithmetic that
    leaves the finite float range.
    """
    head_ref, ref = _load(reference)
    head_can, can = _load(candidate)
    if head_ref != head_can:
        raise ValueError("column names or order differ")
    names = head_ref[1:]
    if not names:
        raise ValueError("no signal columns to compare")
    tols = _check_tolerances(tolerances, names)
    time = ref[0]
    if time != can[0]:
        raise ValueError("time grids differ (values or length)")
    signals = {}
    for name, r, c in zip(names, ref[1:], can[1:]):
        atol, rtol = tols[name]
        max_abs, failed, first = 0.0, 0, None
        for t, x, y in zip(time, r, c):
            diff = abs(y - x)
            limit = atol + rtol * abs(x)
            if not (math.isfinite(diff) and math.isfinite(limit)):
                raise ValueError(f"{name}: non-finite arithmetic at time {t}")
            max_abs = max(max_abs, diff)
            if diff > limit:
                failed += 1
                if first is None:
                    first = t
        signals[name] = {"max_abs": max_abs, "failed": failed, "first_failure_time": first}
    return {
        "passed": all(s["failed"] == 0 for s in signals.values()),
        "samples": len(time),
        "signals": signals,
    }
