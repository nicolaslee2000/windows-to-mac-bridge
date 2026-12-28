# Sharing and releases

## Keep local work local

The [root ignore file](../.gitignore) is the adapter allowlist. It ignores new top-level items and everything inside apps except the package marker and individually approved adapter folders. A checkout can list more recipes than a clean clone because discovery reads local folders, regardless of Git tracking.

| Material | Location | Published |
|---|---|---|
| Framework, generic tests, project skill and guides | framework, tests, .agents/skills, docs | Source repository |
| Selected adapter source, tests and reviewed evidence | apps/amesim | Source repository |
| New applications and their research | apps/SLUG | Local until explicitly selected |
| Personal notes, builds and generated output | local, build, dist | Never |
| Per-user settings, models and logs | Application Support | Never |
| Small setup disk and checksum | Versioned GitHub release | Yes, after inspection |
| Licensed media and configured offline disk | Approved private storage outside Git | Only through an authorized distribution channel |

Branches and tags share the same Git object store. Do not use a remote branch for personal work. Ignoring a file cannot undo earlier commits. For local version history, keep a separate repository outside this checkout.

## Select another application

1. Review the entire app directory for user data, endpoints, binaries, outputs and proprietary examples. Obtain an explicit decision to share that app.
2. Add one literal line such as !/apps/demo/ under the app allowlist. Keep the recipe and README together. Stage only that directory and the selection change. No force-add is needed.
3. Inspect the staged tree, including new files. Review each commit that will be pushed. The checker rejects unselected app paths, generated directories, links, oversized or non-text files and common credential patterns. It cannot recognize every secret.
4. Push only the reviewed branch. If a sensitive file entered history, stop publishing. Remove access, rotate any exposed credentials and coordinate history cleanup with the repository owner.

~~~sh
git status --short
git diff --cached --stat
git diff --cached --check
python3 tools/check_share.py --history
python3 -m unittest discover -q
~~~

For an initial commit without HEAD, omit --history. Repeat with --history after committing. Clone the intended branch into an empty folder and run the offline suite again. Check ./wmb list in the clone. Private adapters and per-user settings must be absent.

## Build the small setup disk

Use an Apple silicon Mac with Apple Command Line Tools, working Rosetta 2 and Python 3.9 or later. Run the following in a reviewed checkout. Use a fresh output directory for each build.

~~~sh
/usr/bin/python3 -B apps/amesim/native/build.py dist/release
cd dist/release
shasum -a 256 -c Amesim-2604-Mac-Setup-1.0.0.dmg.sha256
hdiutil verify Amesim-2604-Mac-Setup-1.0.0.dmg
~~~

The builder copies an explicit file list. The launcher uses the recipient's /usr/bin/python3. The setup assistant checks runtime hashes and creates the wrapper locally. It does not contain Siemens files or private configuration. Only this small DMG and its own checksum may be attached to a GitHub release. Select the two filenames explicitly. Never upload an output directory or use a wildcard.

## Build a separate internal offline disk

Do this only with permission to supply the original media to the intended recipients. Start from the authorized 2604 Windows ZIP. Supply WMB_SERVER and WMB_DESK_URL from an approved private configuration source for this process only. Neither setting may contain credentials. Set ZIP to the original archive's absolute path and OUT to a new private folder outside the repository.

~~~sh
/usr/bin/python3 -B apps/amesim/native/build.py "$OUT" --offline "$ZIP"
~~~

The offline build verifies the pinned archive, stages the original ZIP unchanged and includes a checked engine plus a template without the unused game porting toolkit. It embeds only the two shared addresses as setup defaults. No installed wrapper, license files, accounts, bookings, activity history, results or personal models are copied. The disk still requires Rosetta and Apple Command Line Tools on the destination Mac. License checkout needs the approved network.

## Inspect both editions

Mount each image read-only. Point DISK at its mounted volume. Verify the app signature and dependencies. For the offline edition, run the final command to hash all three media files again.

~~~sh
codesign --verify --strict --deep "$DISK/Install Amesim.app"
"$DISK/Install Amesim.app/Contents/MacOS/setup" --check
"$DISK/Install Amesim.app/Contents/Helpers/amesim-mac.app/Contents/MacOS/amesim-mac" --package-check
"$DISK/Install Amesim.app/Contents/MacOS/setup" --check-media "$DISK/Media"
~~~

Review the exact files and hashes. The setup edition must have neither Media nor OrgDefaults.plist. Distribute the hash via a trusted channel. Both editions use ad hoc local signing. They have not been notarized. See [Apple's app safety guidance](https://support.apple.com/en-us/102445). Ask IT to review any block. Keep security controls enabled.

An employee pilot still requires an independent clean Mac, review of the Siemens terms by an authorized person, verification of all 88 components, a toolchain test, an approved reservation, a representative model and a confirmed seat return. A package that passes integrity checks has not yet passed that entire workflow.
