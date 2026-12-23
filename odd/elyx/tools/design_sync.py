#!/usr/bin/env python3
"""Keep the Elyx design (odd/elyx/design) in step with the frontend code it mirrors.

The manifest odd/elyx/design/sync.json is the single source of truth. For every
.elyx file it lists the code `sources` the design reflects and the `commit` the
design was last synced to. Files with frames also carry that commit, shortened,
as `meta.syncedCommit` on their layers, so it shows in Elyx's Layer Data panel.
Only `stamp` writes either value.

A design is stale when a commit after its recorded one touches any of its
sources. Usage (from anywhere inside the repository):

  design_sync.py check [--rev REV] [--quiet]   exit 1 if any design is stale/broken
  design_sync.py stamp --all | DESIGN...       record the latest commit of the sources
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

DESIGN_DIR = Path("odd/elyx/design")
MANIFEST = DESIGN_DIR / "sync.json"
SCHEMA = 1
SHORT = 12

_SHA = re.compile(r"^[0-9a-f]{40}$")
_MIRROR = re.compile(r'syncedCommit:\s*"([0-9a-f]*)"')
_TOP_LEVEL_FRAME = re.compile(r"^(?:export\s+)?[\w-]+\s*=\s*frame\b", re.MULTILINE)
_CODE_REF = re.compile(r'"(frontend/[^"#]+)(?:#[^"]*)?"')


# ---------------------------------------------------------------- domain ----

class ManifestError(ValueError):
    """The manifest is not a valid sync.json."""


@dataclass(frozen=True)
class DesignEntry:
    path: str                 # relative to the design project
    sources: tuple[str, ...]  # relative to the repository root
    commit: str               # full sha the design was synced to


@dataclass(frozen=True)
class Facts:
    """What the repository says about one entry; gathered at the boundary."""
    design_exists: bool
    commit_known: bool
    commit_in_history: bool
    newer_commits: tuple[str, ...]
    missing_sources: tuple[str, ...]
    dirty_sources: tuple[str, ...]
    mirror_required: bool
    mirror_values: tuple[str, ...]
    unlisted_code_refs: tuple[str, ...]


@dataclass(frozen=True)
class Assessment:
    status: str               # "ok" | "stale" | "broken"
    problems: tuple[str, ...]
    warnings: tuple[str, ...]


def assess(entry: DesignEntry, f: Facts) -> Assessment:
    broken = _broken_reasons(entry, f)
    stale = () if broken else _stale_reasons(f)
    warnings = tuple(f"source has uncommitted changes: {s}" for s in f.dirty_sources)
    status = "broken" if broken else "stale" if stale else "ok"
    return Assessment(status, broken + stale, warnings)


def _broken_reasons(entry: DesignEntry, f: Facts) -> tuple[str, ...]:
    reasons = []
    if not f.design_exists:
        reasons.append("design file does not exist")
    if not f.commit_known:
        reasons.append(f"recorded commit {entry.commit[:SHORT]} is unknown to this repository")
    elif not f.commit_in_history:
        reasons.append(f"recorded commit {entry.commit[:SHORT]} is not in the checked history")
    reasons += [f"source no longer exists: {s}" for s in f.missing_sources]
    reasons += [f"code referenced in the design is not in sources: {s}" for s in f.unlisted_code_refs]
    reasons += _mirror_reasons(entry, f)
    return tuple(reasons)


def _mirror_reasons(entry: DesignEntry, f: Facts) -> list[str]:
    if not f.mirror_required or not f.design_exists:
        return []
    if not f.mirror_values:
        return ["layers carry no meta.syncedCommit"]
    expected = entry.commit[:SHORT]
    wrong = sorted({v for v in f.mirror_values if v != expected})
    return [f"meta.syncedCommit {v} disagrees with sync.json ({expected})" for v in wrong]


def _stale_reasons(f: Facts) -> tuple[str, ...]:
    if not f.newer_commits:
        return ()
    shas = ", ".join(c[:SHORT] for c in f.newer_commits)
    return (f"stale: sources changed after the synced commit in {shas}",)


def parse_manifest(raw: object) -> tuple[DesignEntry, ...]:
    if not isinstance(raw, dict) or raw.get("schema") != SCHEMA:
        raise ManifestError(f"sync.json must be an object with schema {SCHEMA}")
    designs = raw.get("designs")
    if not isinstance(designs, dict):
        raise ManifestError("sync.json needs a 'designs' object")
    return tuple(_parse_entry(path, value) for path, value in sorted(designs.items()))


def _parse_entry(path: str, value: object) -> DesignEntry:
    if not isinstance(value, dict):
        raise ManifestError(f"{path}: entry must be an object")
    sources, commit = value.get("sources"), value.get("commit")
    if not isinstance(sources, list) or not sources or not all(isinstance(s, str) and s for s in sources):
        raise ManifestError(f"{path}: 'sources' must be a non-empty list of paths")
    if not isinstance(commit, str) or not _SHA.match(commit):
        raise ManifestError(f"{path}: 'commit' must be a full 40-character sha")
    return DesignEntry(path, tuple(sources), commit)


def render_manifest(entries: tuple[DesignEntry, ...]) -> str:
    designs = {e.path: {"sources": list(e.sources), "commit": e.commit} for e in entries}
    return json.dumps({"schema": SCHEMA, "designs": designs}, indent=2) + "\n"


# ------------------------------------------------------- elyx source text ---

def requires_mirror(text: str) -> bool:
    return bool(_TOP_LEVEL_FRAME.search(text))


def mirror_values(text: str) -> tuple[str, ...]:
    return tuple(sorted(set(_MIRROR.findall(text))))


def restamp_text(text: str, commit: str) -> str:
    return _MIRROR.sub(f'syncedCommit: "{commit[:SHORT]}"', text)


def code_refs(text: str) -> set[str]:
    return set(_CODE_REF.findall(text))


# ------------------------------------------------------------ git boundary --

class Repo:
    def __init__(self, root: Path):
        self.root = root

    @classmethod
    def discover(cls) -> "Repo":
        out = subprocess.run(["git", "rev-parse", "--show-toplevel"],
                             capture_output=True, text=True, check=True).stdout.strip()
        return cls(Path(out))

    def git(self, *args: str, check: bool = True) -> subprocess.CompletedProcess:
        return subprocess.run(["git", *args], cwd=self.root, capture_output=True, text=True, check=check)

    def commit_known(self, sha: str) -> bool:
        return self.git("cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode == 0

    def is_ancestor(self, sha: str, rev: str) -> bool:
        return self.git("merge-base", "--is-ancestor", sha, rev, check=False).returncode == 0

    def commits_touching(self, sources: tuple[str, ...], since: str, rev: str) -> tuple[str, ...]:
        out = self.git("rev-list", f"{since}..{rev}", "--", *sources).stdout.split()
        return tuple(reversed(out))

    def dirty(self, sources: tuple[str, ...]) -> tuple[str, ...]:
        out = self.git("status", "--porcelain", "--", *sources).stdout.splitlines()
        return tuple(line[3:] for line in out if line.strip())

    def last_commit(self, sources: tuple[str, ...]) -> str | None:
        out = self.git("log", "-1", "--format=%H", "HEAD", "--", *sources).stdout.strip()
        return out or None


def gather(repo: Repo, entry: DesignEntry, rev: str) -> Facts:
    design = repo.root / DESIGN_DIR / entry.path
    text = design.read_text() if design.is_file() else ""
    known = repo.commit_known(entry.commit)
    in_history = known and repo.is_ancestor(entry.commit, rev)
    return Facts(
        design_exists=design.is_file(),
        commit_known=known,
        commit_in_history=in_history,
        newer_commits=repo.commits_touching(entry.sources, entry.commit, rev) if in_history else (),
        missing_sources=tuple(s for s in entry.sources if not (repo.root / s).exists()),
        dirty_sources=repo.dirty(entry.sources),
        mirror_required=requires_mirror(text),
        mirror_values=mirror_values(text),
        unlisted_code_refs=tuple(sorted(code_refs(text) - set(entry.sources))),
    )


def load_entries(repo: Repo) -> tuple[DesignEntry, ...]:
    return parse_manifest(json.loads((repo.root / MANIFEST).read_text()))


def unmapped_designs(repo: Repo, entries: tuple[DesignEntry, ...]) -> list[str]:
    design_dir = repo.root / DESIGN_DIR
    on_disk = {p.relative_to(design_dir).as_posix() for p in design_dir.rglob("*.elyx")
               if not any(part.startswith(".") for part in p.relative_to(design_dir).parts)}
    return sorted(on_disk - {e.path for e in entries})


# -------------------------------------------------------------------- cli ---

def cmd_check(repo: Repo, rev: str, quiet: bool) -> int:
    entries = load_entries(repo)
    failing = 0
    for entry in entries:
        result = assess(entry, gather(repo, entry, rev))
        failing += result.status != "ok"
        if quiet and result.status == "ok":
            continue
        print(f"[{result.status}] {entry.path} @ {entry.commit[:SHORT]}")
        for line in result.problems:
            print(f"    - {line}")
        for line in result.warnings:
            print(f"    ! {line}")
    for path in unmapped_designs(repo, entries):
        failing += 1
        print(f"[broken] {path}\n    - design is not listed in sync.json: add its sources, then stamp it")
    if failing:
        print(f"\n{failing} design(s) out of sync with the frontend. Update the .elyx, then run:\n"
              f"  python3 odd/elyx/tools/design_sync.py stamp <design>   (or --all)")
    return 1 if failing else 0


def cmd_stamp(repo: Repo, targets: list[str], stamp_all: bool) -> int:
    entries = load_entries(repo)
    known = {e.path for e in entries}
    unknown = [t for t in targets if t not in known]
    if unknown or not (targets or stamp_all):
        print(f"unknown design(s): {', '.join(unknown)}" if unknown else "pass DESIGN... or --all",
              file=sys.stderr)
        return 2
    chosen = known if stamp_all else set(targets)
    stamped = tuple(_stamp(repo, e) if e.path in chosen else e for e in entries)
    (repo.root / MANIFEST).write_text(render_manifest(stamped))
    return 0


def _stamp(repo: Repo, entry: DesignEntry) -> DesignEntry:
    commit = repo.last_commit(entry.sources)
    if commit is None:
        raise SystemExit(f"{entry.path}: no commit touches its sources")
    for path in repo.dirty(entry.sources):
        print(f"warning: {entry.path}: {path} has uncommitted changes; stamped at {commit[:SHORT]}")
    design = repo.root / DESIGN_DIR / entry.path
    if design.is_file():
        design.write_text(restamp_text(design.read_text(), commit))
    print(f"{entry.path} -> {commit[:SHORT]}")
    return DesignEntry(entry.path, entry.sources, commit)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="fail if a design is stale or broken")
    check.add_argument("--rev", default="HEAD", help="revision to check (default HEAD)")
    check.add_argument("--quiet", action="store_true", help="print only failing designs")
    stamp = sub.add_parser("stamp", help="record the latest commit of each design's sources")
    stamp.add_argument("designs", nargs="*", help="design paths as listed in sync.json")
    stamp.add_argument("--all", action="store_true", help="stamp every design")
    args = parser.parse_args(argv)
    repo = Repo.discover()
    try:
        if args.command == "check":
            return cmd_check(repo, args.rev, args.quiet)
        return cmd_stamp(repo, args.designs, args.all)
    except ManifestError as error:
        print(f"sync.json: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
