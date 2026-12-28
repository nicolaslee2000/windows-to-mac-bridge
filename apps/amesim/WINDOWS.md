# Windows reference runs for Amesim 2604

Purpose — collect independent results for the same five stock examples as the Mac pilot. The scripts use the Siemens Python API, the installed GCC compiler and local copies of the installed examples. This kit contains no software from Siemens, project files or license settings. The scripts have been run under the Mac bridge. A supported Windows reference is still needed.

## Before running

- Use an approved Windows workstation with the full matching 2604 release, its default demo libraries and Python support. Record the build, patch level, compiler, units and any warnings. Leave production models closed.
- Reserve a seat with the normal booking service. Wait for authorization under the actual Windows login before starting. Confirm the machine already has the correct license configuration. Never include a server address in exported results.
- Extract the kit into a **new, empty, writable** directory on a local disk. Use a short path such as `C:\Work\Reference2604`. Keep the `spring` and `libraries` folders separate. Each contains one script. A rerun needs a new extraction.
- Open the Windows **Command Prompt** configured for that installation. Check that `echo %AME%` is the intended 2604 Amesim directory and that `"%AME%\python.bat"` exists. Use the vendor environment for this specific version. The commands below assume the example extraction path.

## Run in order

```bat
cd /d C:\Work\Reference2604\spring
set "PYTHONNOUSERSITE=1"
set "PYTHONDONTWRITEBYTECODE=1"
call "%AME%\python.bat" -u solver_trial.py
echo %ERRORLEVEL%
```

Continue only after exit 0, with `records.json` and three CSVs present. This trial uses the original tutorial settings and then stricter settings at two masses.

```bat
cd /d C:\Work\Reference2604\libraries
call "%AME%\python.bat" -u examples.py
echo %ERRORLEVEL%
```

Expect exit 0, `records.json` and six CSVs. The fuel-cell demo uses three numbered datasets. All runs save and reopen the model and compare the selected outputs. On any failure, record the error privately and retain the working directory for diagnostics.

Close all test clients. Confirm the checkout has returned and release your booking, including on failure.

## Return only the evidence

On an approved private path, keep this layout for the results. Exclude all other files, especially vendor models, temporary binaries, environment settings and logs.

```text
spring/
  records.json  default.csv  base.csv  lighter.csv
libraries/
  records.json  cylinder.csv  hydraulic.csv  exchanger.csv
  sofc_700.csv  sofc_750.csv  sofc_800.csv
```

Check both `records.json` files against the Mac reports before comparing numbers. The same models must have matching `model_sha256` values, sample counts, run settings and successful reopen checks. Review the Python version, compiler and product patch level as well. If a model fingerprint differs, establish why before interpreting numerical differences.

Compare matching CSVs with the Mac bridge's `./wmb amesim compare` command, with the Windows export as the reference. Agree on per-signal tolerances before inspecting differences. Report mismatched time grids explicitly. A successful demonstration covers these examples and the tested versions only.
