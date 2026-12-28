"""Fresh, independent copies of installed 2604 demos. Run in Amesim Python only."""
import csv
import hashlib
import json
import math
import os
import platform
from pathlib import Path
import shutil
import time

# File base, vendor path, alias, signals (CSV column, description, unit), grid.
CASES = (
    ("cylinder", "TH/IronCylinder.ame", "th_solid_properties",
     (("temperature_C", "temperature at port 1", "degC"),), 2001, 2000),
    ("hydraulic", "Hydr/Wheatstone.ame", "variableorifice",
     (("pressure_bar", "pressure at port 2", "bar"),), 401, 4),
    ("exchanger", "THH/HeatExchanger_step1.ame", "thf_pipe_heat",
     (("temperature_C", "Diesel output temperature", "degC"),), 401, 40),
    ("sofc", "FC/SOFCpolarizationCurve.ame", "fcsocstack_signal_ports",
     (("temperature_C", "temperature at port 1", "degC"),
      ("stack_A", "output stack current", "A"),
      ("stack_V", "output stack voltage", "V"),
      ("cell_V", "cell voltage", "V"),
      ("current_density_mA_cm2", "stack current density", "mA/cm**2")), 1001, 1000),
)


def validate(rows, count, stop, temperature=None):
    if len(rows) != count:
        raise ValueError(f"Expected {count} samples, got {len(rows)}.")
    for i, row in enumerate(rows):
        if not all(math.isfinite(x) for x in row) or not math.isclose(
                row[0], stop * i / (count - 1), abs_tol=1e-8, rel_tol=1e-10):
            raise ValueError(f"Nonfinite result or unexpected time grid at sample {i}.")
        if temperature is not None:
            _, temp, current, volts, cell, density = row
            if (not math.isclose(temp, temperature) or not math.isclose(volts, 14 * cell, abs_tol=1e-9)
                    or not math.isclose(density, 2.5 * current, abs_tol=1e-8)):
                raise ValueError(f"Inconsistent SOFC batch or stack units at sample {i}.")
    if math.isclose(rows[0][-1], rows[-1][-1]):
        raise ValueError("Expected a changing signal.")


def read(api, alias, signals, dataset):
    variables = {}
    wanted = {(desc, unit) for _, desc, unit in signals}
    for obj in api.AMECreateParVarIteration(alias, api.ame_parvar_all):
        if not api.AMEIsVariable(obj) or not api.AMEIsSavedVariable(obj):
            continue
        key = tuple(api.AMEGetVariableInfos(obj)[2:4])
        if key in wanted:
            args = (obj, dataset) if dataset else (obj,)
            values = api.AMEGetVariableValues(*args)
            if key in variables and values != variables[key]:
                raise ValueError(f"Ambiguous signal on {alias} for {key}.")
            variables[key] = values
    if set(variables) != wanted:
        raise ValueError(f"Missing signal on {alias}.")
    columns = [variables[desc, unit] for _, desc, unit in signals]
    times = [t for t, _ in columns[0]]
    if any([t for t, _ in column] != times for column in columns[1:]):
        raise ValueError("Signal grids differ.")
    return list(zip(times, *[[value for _, value in column] for column in columns]))


def run():
    import ame_apy as api

    library = Path(os.environ["AME"]) / "demo/Libraries"
    if Path("records.json").exists() or any(
            any(Path.cwd().glob(name + "_.*")) for name, *_ in CASES):
        raise FileExistsError("Use a new empty run folder.")
    records = []
    api.AMEInitAPI(False)
    try:
        for name, source, alias, signals, count, stop in CASES:
            sample = Path(name + ".ame")
            with (library / source).open("rb") as src, sample.open("xb") as dst:
                shutil.copyfileobj(src, dst)
            model_sha256 = hashlib.sha256(sample.read_bytes()).hexdigest()
            api.AMEOpenAmeFile(sample.name)
            api.AMESetCompiler("ame_gcc64")
            start = time.perf_counter()
            api.AMEGenerateCode()
            if any(Path.cwd().glob(name + "_.results*")):
                raise RuntimeError(f"Existing results in {source}. Use a fresh demo.")
            compiled = time.perf_counter()
            api.AMERunSimulation()
            solved = time.perf_counter()
            datasets = (("1", 700), ("2", 750), ("3", 800)) if name == "sofc" else (("", None),)
            before = {}
            for dataset, temp in datasets:
                result = Path(name + "_.results" + ("." + dataset if dataset else ""))
                if not result.is_file() or not result.stat().st_size:
                    raise RuntimeError(f"Missing fresh results in {source}.")
                rows = read(api, alias, signals, dataset)
                validate(rows, count, stop, temp)
                before[dataset] = rows
            api.AMESaveCircuit()
            api.AMECloseCircuit(False)
            api.AMEOpenAmeFile(sample.name)
            for dataset, temp in datasets:
                rows = read(api, alias, signals, dataset)
                if rows != before[dataset]:
                    raise RuntimeError(f"Reopened {source} has different results.")
                label = name if temp is None else f"{name}_{temp}"
                with open(label + ".csv", "x", newline="") as stream:
                    writer = csv.writer(stream)
                    writer.writerow(["time", *(field for field, _, _ in signals)])
                    writer.writerows(rows)
                print(label, len(rows), "samples saved and reopened", flush=True)
            api.AMECloseCircuit(False)
            records.append(dict(model=source, samples=count, datasets=len(datasets),
                                model_sha256=model_sha256, python=platform.python_version(),
                                compile_s=compiled - start, solve_s=solved - compiled, reopened=True))
    finally:
        api.AMECloseAPI()
    with open("records.json", "x", encoding="utf-8") as stream:
        json.dump(records, stream, indent=2, allow_nan=False)


if __name__ == "__main__":
    run()
