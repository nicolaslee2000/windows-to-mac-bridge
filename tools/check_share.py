#!/usr/bin/env python3
"""Check exactly what Git would share. No network, worktree crawl or file changes."""
import argparse
from pathlib import PurePosixPath
import re
import subprocess
import sys

ROOT_FILES = {".gitignore", "AGENTS.md", "README.md", "wmb", "apps/__init__.py"}
TREES = {"framework", "tools", "tests", "docs", ".agents"}
EXTENSIONS = {".md", ".py", ".swift", ".c", ".h", ".sh", ".json", ".yaml", ".yml"}
PRIVATE = {"output", "outputs", "private", "work", "local", "build", "dist", "prefix",
           "reports", "backups", "drive_c", "logs", "__pycache__", "models", "media"}
BAD = re.compile(
    r"/Users/[A-Za-z0-9._-]+/|-----BEGIN [A-Z ]*PRIVATE KEY-----|"
    r"\b(?:gh[pousr]_|github_pat_)[a-zA-Z0-9_]{20,}|\bAKIA[A-Z0-9]{16}\b|"
    r"\b(?:10\.\d+|192\.168|172\.(?:1[6-9]|2\d|3[01]))\.\d{1,3}\.\d{1,3}\b|"
    r"\b\d{2,5}@[\w.-]+\.[a-zA-Z]{2,}\b(?!\.)", re.I)


def git(*args):
    return subprocess.check_output(["git", *args])


def selection(ignore):
    return set(re.findall(r"^!/apps/([a-z0-9]+(?:-[a-z0-9]+)*)/$", ignore, re.M))


def check_path(name, allowed):
    path = PurePosixPath(name)
    if name in ROOT_FILES:
        return
    if not name.isascii() or not re.fullmatch(r"[a-zA-Z0-9_./-]+", name):
        raise ValueError("unexpected filename")
    if len(path.parts) < 2 or (path.parts[0] not in TREES and
            not (len(path.parts) > 2 and path.parts[0] == "apps" and path.parts[1] in allowed)):
        raise ValueError("unapproved tree or adapter")
    if path.parts[0] == ".agents" and path.parts[1] != "skills":
        raise ValueError("only project skills belong under .agents")
    if any(part.lower() in PRIVATE or part.lower().endswith(".app") for part in path.parts):
        raise ValueError("private or generated path")
    if path.suffix not in EXTENSIONS or ".local." in name:
        raise ValueError("unexpected file type")


def check_blob(data):
    if len(data) > 512 * 1024 or b"\0" in data:
        raise ValueError("binary or oversized source")
    for match in BAD.finditer(data.decode("utf-8")):
        if match[0].lower().endswith((".example", ".invalid", ".test")):
            continue
        raise ValueError("possible personal path, credential or endpoint")


def audit(tree, seen):
    records = git("ls-tree", "-r", "-z", tree).split(b"\0")
    files = {}
    for record in filter(None, records):
        info, name = record.split(b"\t", 1)
        mode, kind, oid = info.decode().split()
        files[name.decode()] = (mode, kind, oid)
    if ".gitignore" not in files:
        raise ValueError("Missing .gitignore and adapter selection")
    allowed = selection(git("cat-file", "blob", files[".gitignore"][2]).decode())
    problems = []
    for app in allowed:
        for req in ("recipe.json", "README.md"):
            if f"apps/{app}/{req}" not in files:
                problems.append(f"apps/{app} needs {req}")
    for path, (mode, kind, oid) in files.items():
        try:
            if kind != "blob" or mode not in {"100644", "100755"}:
                raise ValueError("links and submodules are excluded")
            check_path(path, allowed)
            if oid not in seen:
                if int(git("cat-file", "-s", oid)) > 512 * 1024:
                    raise ValueError("oversized source")
                check_blob(git("cat-file", "blob", oid))
                seen.add(oid)
        except ValueError as exc:
            problems.append(f"{path!r} — {exc}")
    if problems:
        raise ValueError("\n".join(problems))
    print(f"{tree[:10]}  {len(files)} source files  adapters: {', '.join(sorted(allowed)) or 'none'}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--history", action="store_true", help="also review every ancestor of HEAD")
    args = parser.parse_args()
    seen = set()
    try:
        audit(git("write-tree").decode().strip(), seen)
        if args.history:
            for rev in git("rev-list", "HEAD").decode().splitlines():
                audit(rev, seen)
    except (ValueError, subprocess.CalledProcessError) as exc:
        print(f"Share check failed.\n{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
