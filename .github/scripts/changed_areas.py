"""Decide which CI areas a pull request needs, from the files it changes.

Reads NUL-separated paths on stdin (`git diff --name-only -z`) and prints one
`area=true|false` line per area, the format of GITHUB_OUTPUT. A path nobody
classified runs every area: a missing rule costs minutes, never a skipped test.
"""

import sys

AREAS = ("backend", "frontend", "pdfgenerator", "arca-processor")
AREA_BY_PREFIX = {f"{area}/": area for area in AREAS} | {
    # backend/tests/unit/test_pre_commit_hook.py runs the hook.
    ".githooks/": "backend",
}
UNTESTED_PREFIXES = (
    "docs/",
    "odd/",
    "spec/",
    ".agents/",
    ".claude/",
    ".impeccable/",
    ".pi/",
)
UNTESTED_FILES = frozenset({"kanvas.json", "skills-lock.json", ".mcp.json"})


def _is_untested(path: str) -> bool:
    is_root_markdown = "/" not in path and path.endswith(".md")
    return (
        path.startswith(UNTESTED_PREFIXES) or path in UNTESTED_FILES or is_root_markdown
    )


def areas_to_run(paths: list[str]) -> set[str]:
    if not paths:
        return set(AREAS)
    areas = set()
    for path in paths:
        area = next((a for p, a in AREA_BY_PREFIX.items() if path.startswith(p)), None)
        if area:
            areas.add(area)
        elif not _is_untested(path):
            return set(AREAS)
    return areas


def main() -> None:
    selected = areas_to_run([p for p in sys.stdin.read().split("\0") if p])
    for area in AREAS:
        print(f"{area}={str(area in selected).lower()}")


if __name__ == "__main__":
    main()
