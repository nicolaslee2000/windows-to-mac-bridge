"""Run in the vendor's Windows Python with a booked seat, inside an empty folder."""
import csv
import hashlib
from pathlib import Path
import json
import math
import os
import platform
import shutil
import time

MASS = "mass@mass_friction_endstops"
POSITION = "x1@mass_friction_endstops"


def run():
    import ame_apy as api

    example = Path(os.environ["AME"]) / "demo/Tutorials/win64/SimpleMassSpring.ame"
    local = Path("trial.ame")
    if any(Path.cwd().glob("trial_.*")) or Path("records.json").exists():
        raise FileExistsError("Use a new empty run folder.")
    with example.open("rb") as src, local.open("xb") as dst:
        shutil.copyfileobj(src, dst)
    model_sha256 = hashlib.sha256(local.read_bytes()).hexdigest()
    records = []
    api.AMEInitAPI(False)
    try:
        api.AMEOpenAmeFile(local.name)
        if api.AMEGetParameterValue(MASS) != ("100", "kg"):
            raise ValueError("Unexpected starting mass for the 2604 tutorial.")
        api.AMESetCompiler("ame_gcc64")
        for label, mass, tolerance in (("default", 100, None), ("base", 100, "1e-11"),
                                       ("lighter", 25, "1e-11")):
            api.AMESetParameterValue(MASS, str(mass))
            if tolerance is not None:
                api.AMESetRunParameter("tolerance", tolerance)
                api.AMESetRunParameter("interval_s", "0.0078125")
                api.AMESetRunParameter("discontinuity_printout", "0")
            print("Compiling", label, flush=True)
            t0 = time.perf_counter()
            api.AMEGenerateCode()
            t1 = time.perf_counter()
            api.AMERunSimulation()
            t2 = time.perf_counter()
            rows = api.AMEGetVariableValues(POSITION)
            samples = 101 if tolerance is None else 1281
            if len(rows) != samples or any(not math.isfinite(x) or not math.isclose(
                    t, 10 * i / (samples - 1), abs_tol=1e-9, rel_tol=0)
                    for i, (t, x) in enumerate(rows)):
                raise ValueError(f"{label} needs all {samples} samples from 0 to 10 seconds.")
            api.AMESaveCircuit()
            api.AMECloseCircuit(False)
            api.AMEOpenAmeFile(local.name)
            value, unit = api.AMEGetParameterValue(MASS)
            if float(value) != mass or unit != "kg" or api.AMEGetVariableValues(POSITION) != rows:
                raise RuntimeError("The saved data did not survive reopening.")
            with open(label + ".csv", "x", newline="") as stream:
                writer = csv.writer(stream)
                writer.writerow(("time", "x_m"))
                writer.writerows(rows)
            records.append(dict(case=label, mass_kg=mass, samples=len(rows),
                                model_sha256=model_sha256, python=platform.python_version(),
                                tolerance=float(api.AMEGetRunParameter("tolerance")),
                                interval_s=float(api.AMEGetRunParameter("interval_s")),
                                compile_s=t1 - t0, solve_s=t2 - t1, reopened=True))
            print(label, "saved and reopened", len(rows), "samples", flush=True)
        api.AMECloseCircuit(False)
    finally:
        api.AMECloseAPI()
    with open("records.json", "x", encoding="utf-8") as stream:
        json.dump(records, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    run()
