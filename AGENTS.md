# Working in this checkout

Read README.md and the relevant adapter before changing a workflow. For a new port or diagnosis use the windows-mac-bridge skill. Check each working version and the first failing step. Make one reversible change and keep the original working installation available.

- Run ./wmb list and ./wmb doctor SLUG before live checks. A missing wrapper on a new Mac is expected.
- Test against disposable copies. Ask a human to review terms, privacy choices and credentials. Use the existing booking workflow for licensed operation and confirm return after closing the client.
- Create new apps locally in apps/SLUG. Keep their documentation and tests in that directory. Only explicitly approved adapters may be added to the allowlist. Keep media, user data, private settings and generated packages out of source control.
- Run python3 -m unittest discover -q and python3 tools/check_share.py after staging. Review the staged diff and check a clean clone before a release. Never attach a configured offline disk to a source release.
- Record evidence, limitations and a rollback path. A working launch alone does not demonstrate a correct workload.
