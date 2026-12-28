# Can our Mac users work with Simcenter Amesim?

**Original proposal · One Mac, one authorized seat, one reference model**

The local trial has since run. See the [2604 setup, measured results and remaining checks](README.md) for current status. This document preserves the original scope and estimates.

Give an engineer on a Mac a reliable way to open, edit and run an Amesim model. Start with a small non-confidential example whose correct behavior is already known on Windows. The pilot ends with a repeatable demonstration or a documented reason to stop.

## What we would demonstrate

1. Launch from a Mac icon and obtain a license through the existing approved process.
2. Open a copy of the reference model, change one parameter, compile, solve and export results. Repeat after saving and reopening. Confirm the seat is released on exit.
3. Compare both runs against the same Amesim release, model, solver settings and parameter values on a supported Windows machine. Record compiler, library versions, run times and warnings.

For example, use a small hydraulic circuit with a known pressure response. Before testing, the model owner selects outputs such as peak pressure, settling time and steady-state flow, as well as appropriate absolute and relative tolerances. Compare traces on a common time grid and check event timing separately. A plot that looks similar is insufficient evidence.

## Two ways to deliver it

| Route | What runs on the Mac | When to use it |
|---|---|---|
| Existing company Windows workstation | An approved remote session for full editing, or a job submission and results client for batch studies | First choice for engineering use if entitlement and IT policy allow it. Keeps the solver, toolchain and data on approved infrastructure. Requires connectivity. |
| Local compatibility experiment | An isolated Windows compatibility environment running the installer, editor, compiler and solver | Use when offline work or local computation matters. Check vendor terms, technical support and dependencies first. Success on one version covers only the tested workflow. |

[Siemens documents a bundled Windows compiler and the ameopen Python API in release 2612](https://blogs.sw.siemens.com/simcenter/whats-new-in-simcenter-amesim-2612/). If the installed release supports suitable automation, a Mac client could submit parameter sweeps to the existing host and return plots. Full schematic editing needs the application interface. The available release, modules and automation entitlements need confirmation.

## Decision and budget

**First checkpoint.** Identify the actual release and required add-ons, confirm the supported operating systems and permitted deployment, and arrange the reference result. Check the existing [Siemens licensing setup](https://community.sw.siemens.com/s/article/Install-AMESim-on-Window-Machine) without changing the license server. A seat reservation alone does not establish a right to use a new execution environment.

**Local experiment.** With a reusable launcher and installer available, budget 45–120 minutes of agent time for installation and license checkout. If successful, allow 2–6 hours total to attempt the reference comparison. These preliminary estimates exclude access delays, platform development, engineering review and production validation. No commitment to buy software is required to scope the pilot.

**Stop conditions.** Stop the local route if a mandatory component cannot run, use is not authorized, a license cannot be checked out and released normally, or the results disagree beyond the agreed tolerances. Keep the Windows baseline available. [Apple limits general Rosetta support after macOS 27](https://support.apple.com/en-us/102527), so a long-term solution should allow the execution method to change.

**What a pass buys us.** A repeatable demonstration of one model and a list of supported actions. Before wider use, an engineer needs to approve representative production models, custom libraries, interfaces and performance. Repeat those checks after runtime, application or OS updates. Keep model files, license details and proprietary results in the approved environment. AI assistance can be limited to sanitized diagnostics and repeatable setup steps.
