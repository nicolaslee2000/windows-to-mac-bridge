# Simcenter Amesim 2604 on Apple silicon

**Local pilot · 27 December 2026.** The Windows client launches on this Mac, takes a floating license through the existing gate, opens and saves models, compiles, solves and exports results. Five Siemens examples passed the tested workflow. A supported Windows comparison and engineering review are still required for production use.

## Install or open

For a new Mac, follow [the employee guide](START-HERE.md). It covers both the internal offline disk and the [small setup disk](https://github.com/nicolaslee2000/windows-to-mac-bridge/releases/tag/v1.0.0). Both use a dedicated per-user wrapper. For packaging and distribution see [the release guide](../../docs/sharing.md) and [third-party notices](NOTICES.md).

### After installation

1. In Finder press **⌘⇧H** and open **Applications → amesim-mac**. Choose **Open License Desk**. The launcher closes while the booking page opens.
2. Reserve a seat under the Windows login used by this wrapper. Wait for the booking service to show the seat ready. A confirmed reservation can take time to reach the license gate.
3. Reopen **amesim-mac** and choose **Launch with my reservation**. Close the welcome dialog. In Amesim press **Control + O** and browse to `C:\Models`.
4. Try `SpringDemo.ame` for a copy of the stock tutorial. Use **Save As** for experiments. **Show Models in Finder** opens the same folder on the Mac.
5. Exit Amesim normally. Confirm the checkout has returned in License Desk, then release your reservation. Do this even if compilation failed.

The button confirms your existing booking. It does not create, extend or verify a reservation. The license service controls checkout. Keep network access to the authorized license server while working. Only use the launcher or the CLI below. The bare wrapper remembers its last temporary batch job.

## Local files

- `~/Applications/amesim-mac.app` contains the icon and a private copy of the launcher. The released app uses the recipient's Apple Command Line Tools Python. The original pilot launcher used the build machine's Python path.
- `~/Applications/Sikarugir/Amesim 2604 Bridge.app` holds the Windows installation. The setup source is `C:\AmesimSetup`, the product is `C:\Siemens\AME2604` and temporary runs live in `C:\Bridge\runs`.
- `~/Library/Application Support/WindowsToMacBridge/amesim-2604` contains `Models`, `reports`, `logs`, `backups` and the private license endpoint. `C:\Models` points to that Mac folder. Back up the folder separately. Keep personal files out of the installation tree.
- Each successful diagnostic produces a dated report folder. Open its `index.html` directly. The page works offline without starting Amesim or taking a seat. Keep the CSVs next to the page.

## Repeat the checks

From the repository root, start with the local inventory. `verify` and `probe` launch the dedicated wrapper, so close the client first. Neither uses a floating seat.

```sh
./wmb doctor amesim
./wmb amesim verify
./wmb amesim probe
"$HOME/Applications/amesim-mac.app/Contents/MacOS/amesim-mac" --check
```

Once the booking is ready, run one of these at a time. The CLI waits for that process to exit.

```sh
./wmb amesim launch --booked
./wmb amesim smoke --booked
./wmb amesim examples --booked
```

`smoke` runs three cases from a fresh copy of the mass–spring tutorial. `examples` compiles four additional stock models and reads six datasets. Both scripts check that selected outputs survive save and reopen. A private `records.json` holds settings or dataset counts, model fingerprints, Python version and timing. A failed trial may leave temporary files. Use only a complete successful report as evidence.

## What worked

The original pilot used an M5 Pro, Sikarugir Wine 11 revision 2, the installed 2604 client, its 64-bit GCC 13.1.0 and Windows Python 3.13.9. The editor displayed the sketch and library tree, compiled and finished a 10 s simulation. A later launch from Finder opened the precision copy in `C:\Models`. The license service showed a live checkout during use and an available seat after exit and release.

### Display

The original 3024 × 1964 panel initially exposed 1512 × 982 pixels to Wine. Enabling Retina mode and 192 DPI inside this wrapper changed the measured Qt device pixel ratio from 1 to 2. A 450 × 48 logical label rendered at 900 × 96 pixels. The setup assistant writes and checks the corresponding registry values. Other displays still need visual review.

### Numerical check against an exact solution

The [spring trial](solver_trial.py) drives an initially stationary, undamped mass with a 1 N sine at 1 Hz and a spring stiffness of 100,000 N/m. [Independent validation](validation.py) checks the displacement against the closed form at every recorded time. The 10 nm maximum absolute error threshold belongs to this demonstration.

| Mass | Solver tolerance | Output interval | Samples over 10 s | Maximum error |
|---|---:|---:|---:|---:|
| 100 kg, tutorial settings | 1e-5 | 0.1 s | 101 | 59.578 µm, outside threshold |
| 100 kg, tighter | 1e-11 | 1/128 s | 1,281 | 0.916 nm |
| 25 kg, tighter | 1e-11 | 1/128 s | 1,281 | 0.836 nm |

A separate 100 kg control kept the same 101 output points and changed only the tolerance to 1e-11. The maximum error fell to approximately 0.886 nm. The loose tutorial result is a reason to check numerical settings. Its cause cannot be attributed to Wine without an equivalent Windows run. The changes above apply to test copies only.

### Other Siemens examples

[The example runner](examples.py) checks for new result files, expected time grids, changing finite outputs, units and identical values after reopening. For the 14-cell SOFC stack it also checks cell-to-stack voltage and the current-to-density conversion. Repeated runs reproduced all nine exported CSVs byte for byte on this Mac, including the three spring cases.

| Example | Export | Samples | Observed endpoints |
|---|---|---:|---|
| Iron cylinder | Solid temperature | 2,001 | 800 → 446.311 °C in 2,000 s |
| Hydraulic Wheatstone bridge | Orifice pressure at port 2 | 401 | 0 → 14.432 bar in 4 s |
| Heat exchanger, step 1 | Diesel outlet temperature | 401 | 100 → 88.146 °C in 40 s |
| SOFC polarization curve | Cell and stack voltage, current, density and temperature | 3 × 1,001 | 700, 750 and 800 °C batches over 1,000 s. Each starts at 1.02 V per cell. |

The SOFC demo writes `.results.1`, `.results.2` and `.results.3`. Reading the default dataset alone misses these outputs. The interactive report plots the original cell voltage samples against current density. Its cursor shows the nearest measurement on each curve and a dash outside that curve's range. These are stock example results. No company model was used.

## Independent comparison

[Windows instructions](WINDOWS.md) describe how to reproduce the runs on an approved workstation. To create a new kit, choose a fresh destination. Packaging and comparing are offline operations.

```sh
./wmb amesim reference-kit "$HOME/Amesim-2604-Windows-reference.zip"
./wmb amesim compare "$WIN/spring/base.csv" "$MAC/base.csv" "$LIMITS"
```

Here `WIN` is the returned reference folder, `MAC` is the corresponding dated Mac smoke report folder, and `LIMITS` is the path to a JSON object mapping every signal to `[absolute, relative]` limits. For the analytical spring check it is `{"x_m":[1e-8,0]}`. Use an engineering-approved tolerance for each real comparison. Check model fingerprints, run settings and units first. The comparison rejects duplicate labels, different time grids, incomplete columns and nonfinite numbers. Exit 0 means pass, 1 means a numerical difference exceeded the limit and 2 means invalid comparison inputs.

A supported Windows run, custom submodels, third-party compiler integration, 3D views, external interfaces and production workloads remain unverified. The client logged some Qt WebEngine graphics warnings. The tested editor, schematic and simulations still worked. Keep the existing supported environment for production decisions.

## Installation and recovery

**Existing machine** — skip setup. This pilot uses a dedicated `Amesim 2604 Bridge.app` created with the Sikarugir 1.0.31 template. Its Wine environment reports Windows 10 build 19045. The configuration is experimental. Keep vendor support and licensing review separate from a successful run. The [initial pilot brief](PILOT.md) records the original decision criteria.

**Fresh setup** — on another approved Mac, start with the dedicated wrapper, an authorized copy of the exact 2604 Windows ZIP and the Xcode command line tools. Check disk space for the original ZIP, extracted media, full installation and temporary files. Inspect first. Stage only into an absent destination. Verify the app identifier and original loader against the recipe and host code. Leave every other application untouched. The setup app also sets 192 DPI and enables Retina mode inside this prefix only.

```sh
./wmb amesim inspect "$ZIP"
./wmb amesim retina
./wmb amesim stage "$ZIP"
./wmb amesim setup
./wmb amesim install
./wmb amesim verify
./wmb amesim probe
```

In `setup`, initialize Siemens Install, choose privacy preferences and exit at its main screen. `install` shows the terms in an interactive terminal and requires a deliberate answer. It uses Siemens Install 9.0-014 in batch mode. The local adapter disables Java graphics acceleration only for the installer and preserves its standard input. Ordinary graphical setup had stalled at the target-directory check. Never install over an existing target.

- The original full install returned **exit 3** with a pre-install script warning on the fresh target. Wine's `findstr /v` behavior interfered with the empty-directory check. A companion setup step also reported a missing temporary log. Inspect warnings individually. The independent verification subsequently passed all 88 components, and the bundled compiler built and ran a 64-bit executable.
- After the first graphical run, verification flagged a changed Python bytecode cache. The vendor Python source matched the original package. The original cache was restored from the installation media. The launcher now sets `PYTHONDONTWRITEBYTECODE=1` inside the wrapper. A new editor session, solver run and a second complete verification passed. Investigate future verification failures before trusting the installation.
- Configure the approved floating server once via `./wmb amesim server "$ENDPOINT"` using the administrator-provided `port@hostname`. Keep its value out of Git and shared logs. The command stores a private setting. It makes no reservation. The app supplies that address to the client through temporary input and removes the input after the client exits.
- To build a local Finder shortcut, set `WMB_DESK_URL` to the approved HTTPS booking page with no credentials or query. Run `python3 apps/amesim/native/build.py "$HOME/Applications" --launcher`. The build refuses an existing destination. Build replacements in a different empty directory, validate `--check` and keep the previous copy for rollback.
- If an update breaks the launcher, exit the app, check license return, back up Models, and preserve the failed wrapper and logs. Inspect `./wmb doctor amesim`. A stale shortcut can be replaced independently. The [host adapter](../../framework/host.py) preserves the original loader and refuses to replace an unknown version. Restore only a matching, idle wrapper. A wrapper update needs renewed compiler, solver, editor and reference checks.
