# Windows to Mac Bridge

Run a Windows application on an Apple silicon Mac, then test the work you need it to do. Each application has a recipe, an isolated Wine environment and its own checks. The shared framework handles setup, process tracking, diagnostics and recovery.

## Install Simcenter Amesim 2604

**[Download the Mac setup disk](https://github.com/nicolaslee2000/windows-to-mac-bridge/releases/download/v1.0.0/Amesim-2604-Mac-Setup-1.0.0.dmg)** · [Checksums and release notes](https://github.com/nicolaslee2000/windows-to-mac-bridge/releases/tag/v1.0.0) · [Employee instructions](apps/amesim/START-HERE.md)

Use an Apple silicon Mac with macOS 14 or later, working Rosetta 2, Apple Command Line Tools and at least 38 GiB free after downloading. The launcher and installer are locally signed. Ask IT to review a blocked app. The disk is an internal pilot without Apple notarization.

| If you have | What to do |
|---|---|
| The **offline** disk supplied through your organization | Mount it and open **Install Amesim**. Check the prefilled addresses. The disk includes the approved Windows installer and runtime. |
| The **small** disk from this repository | Open **Install Amesim**. Supply the original 2604 Windows ZIP and the license administrator's two addresses. Setup downloads the pinned Wine runtime. |
| A working installation | Open **amesim-mac** in your home Applications folder. Keep the dedicated Sikarugir wrapper in place. |

Set your privacy preferences in Siemens Install, then exit at the main screen. Review the terms in the setup assistant. If the installer reports warnings, review its log before continuing. Setup verifies 88 components and runs compiler and Python checks.

**First use.** Open License Desk from the launcher and reserve a seat for the correct Windows login. Once it is ready, reopen the launcher. Choose **Launch with my reservation**. In Amesim press **Control + O** and open the sample at `C:\Models\SpringDemo.ame`. Close the client and confirm license return before releasing the booking. Even the offline installer needs a network connection for licensed use.

### Evidence and limits

The [Amesim pilot report](apps/amesim/README.md) covers the editor, GCC, solver, Python, save and reopen on five Siemens examples. Nine CSV exports repeated byte for byte on one Mac. The [Windows reference procedure](apps/amesim/WINDOWS.md) and engineering review remain necessary before production decisions. No vendor support or numerical equivalence is implied.

## Develop an adapter

Python 3.9 or newer and the standard library are enough for the offline tests. The build tools and Wine integration run on macOS. Reading recipes and running the offline tests need no seat.

~~~sh
./wmb list
./wmb amesim --help
python3 -m unittest discover -q
# After provisioning the dedicated Windows environment
./wmb doctor amesim
~~~

| Start here | Use it for |
|---|---|
| [Framework guide](docs/framework.md) | Data flow, trust boundaries, modules and failure handling |
| [Add an application](docs/adding-an-app.md) | A new local recipe, adapter, first launch and repeatable workflow |
| [Sharing and releases](docs/sharing.md) | Select an app, inspect Git history, build a DMG and verify its contents |
| [Agent skill](.agents/skills/windows-mac-bridge/SKILL.md) | Diagnose or extend an adapter with a coding assistant |
| [Amesim adapter](apps/amesim) | A working example with setup, a Finder app, tests and numerical checks |

## What goes into Git

New application directories stay local by default. Only reviewed adapters explicitly selected in [the allowlist](.gitignore) ship with the framework. Keep generated output in `dist/`, private notes in `local/` and working files in per-user Application Support. Store proprietary media and configured offline disks outside the checkout. The private release contains only the small setup disk and its checksum.
