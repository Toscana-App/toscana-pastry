"""Tests for design_sync: the guard that keeps odd/elyx/design in step with the frontend.

Run: python3 -m unittest discover -s odd/elyx/tools
"""
import dataclasses
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import design_sync as ds  # noqa: E402

SHA_A = "a" * 40
SHA_B = "b" * 40

IN_SYNC = ds.Facts(
    design_exists=True,
    commit_known=True,
    commit_in_history=True,
    newer_commits=(),
    missing_sources=(),
    dirty_sources=(),
    mirror_required=True,
    mirror_values=(SHA_A[:12],),
    unlisted_code_refs=(),
)


def facts(**overrides):
    return dataclasses.replace(IN_SYNC, **overrides)


ENTRY = ds.DesignEntry(path="screens/login.elyx", sources=("frontend/a.tsx",), commit=SHA_A)


class AssessTests(unittest.TestCase):
    def test_in_sync_design_is_ok(self):
        result = ds.assess(ENTRY, facts())
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.problems, ())

    def test_newer_commit_on_a_source_makes_it_stale(self):
        result = ds.assess(ENTRY, facts(newer_commits=(SHA_B,)))
        self.assertEqual(result.status, "stale")
        self.assertIn(SHA_B[:12], " ".join(result.problems))

    def test_dirty_source_only_warns(self):
        result = ds.assess(ENTRY, facts(dirty_sources=("frontend/a.tsx",)))
        self.assertEqual(result.status, "ok")
        self.assertIn("frontend/a.tsx", " ".join(result.warnings))

    def test_unknown_commit_is_broken(self):
        result = ds.assess(ENTRY, facts(commit_known=False, commit_in_history=False))
        self.assertEqual(result.status, "broken")

    def test_commit_outside_history_is_broken(self):
        result = ds.assess(ENTRY, facts(commit_in_history=False))
        self.assertEqual(result.status, "broken")

    def test_missing_design_file_is_broken(self):
        result = ds.assess(ENTRY, facts(design_exists=False))
        self.assertEqual(result.status, "broken")

    def test_missing_source_is_broken(self):
        result = ds.assess(ENTRY, facts(missing_sources=("frontend/a.tsx",)))
        self.assertEqual(result.status, "broken")

    def test_mirror_that_disagrees_with_manifest_is_broken(self):
        result = ds.assess(ENTRY, facts(mirror_values=(SHA_B[:12],)))
        self.assertEqual(result.status, "broken")

    def test_missing_mirror_is_broken_when_file_has_frames(self):
        result = ds.assess(ENTRY, facts(mirror_values=()))
        self.assertEqual(result.status, "broken")

    def test_token_file_needs_no_mirror(self):
        result = ds.assess(ENTRY, facts(mirror_required=False, mirror_values=()))
        self.assertEqual(result.status, "ok")

    def test_code_reference_missing_from_sources_is_broken(self):
        result = ds.assess(ENTRY, facts(unlisted_code_refs=("frontend/b.tsx",)))
        self.assertEqual(result.status, "broken")
        self.assertIn("frontend/b.tsx", " ".join(result.problems))

    def test_broken_wins_over_stale(self):
        result = ds.assess(ENTRY, facts(newer_commits=(SHA_B,), missing_sources=("x",)))
        self.assertEqual(result.status, "broken")


class ElyxTextTests(unittest.TestCase):
    ELYX = (
        'import "../tokens/colors.elyx" as tokens\n\n'
        "login = frame {\n"
        '  meta: {code: "frontend/a.tsx#A", route: "/login", syncedCommit: "aaaaaaaaaaaa"},\n'
        "  child = frame {\n"
        '    meta: {code: "frontend/c.tsx#C"},\n'
        "  }\n"
        "}\n"
    )

    def test_restamp_replaces_every_mirror_value(self):
        out = ds.restamp_text(self.ELYX, SHA_B)
        self.assertEqual(ds.mirror_values(out), (SHA_B[:12],))
        self.assertNotIn("aaaaaaaaaaaa", out)

    def test_restamp_is_idempotent(self):
        once = ds.restamp_text(self.ELYX, SHA_B)
        self.assertEqual(ds.restamp_text(once, SHA_B), once)

    def test_frames_require_a_mirror(self):
        self.assertTrue(ds.requires_mirror(self.ELYX))

    def test_tokens_file_does_not_require_a_mirror(self):
        self.assertFalse(ds.requires_mirror("export colors = tokens {\n  bg: .white,\n}\n"))

    def test_code_refs_strip_symbols(self):
        self.assertEqual(ds.code_refs(self.ELYX), {"frontend/a.tsx", "frontend/c.tsx"})


class ManifestTests(unittest.TestCase):
    def test_parses_valid_manifest(self):
        raw = {"schema": 1, "designs": {"screens/a.elyx": {"sources": ["frontend/a.tsx"], "commit": SHA_A}}}
        entries = ds.parse_manifest(raw)
        self.assertEqual(entries, (ds.DesignEntry("screens/a.elyx", ("frontend/a.tsx",), SHA_A),))

    def test_rejects_wrong_schema(self):
        with self.assertRaises(ds.ManifestError):
            ds.parse_manifest({"schema": 2, "designs": {}})

    def test_rejects_short_or_non_hex_commit(self):
        raw = {"schema": 1, "designs": {"a.elyx": {"sources": ["f"], "commit": "abc123"}}}
        with self.assertRaises(ds.ManifestError):
            ds.parse_manifest(raw)

    def test_rejects_empty_sources(self):
        raw = {"schema": 1, "designs": {"a.elyx": {"sources": [], "commit": SHA_A}}}
        with self.assertRaises(ds.ManifestError):
            ds.parse_manifest(raw)


def git(repo, *args):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", *args], cwd=repo, env=env, check=True,
                          capture_output=True, text=True).stdout.strip()


class EndToEndTests(unittest.TestCase):
    """Drives the CLI the way a developer does, on a throwaway repository."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.repo = Path(self.tmp.name)
        git(self.repo, "init", "-q", "-b", "main")
        (self.repo / "frontend").mkdir()
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 1;\n")
        self.design_dir = self.repo / "odd/elyx/design"
        (self.design_dir / "screens").mkdir(parents=True)
        self.screen = self.design_dir / "screens/login.elyx"
        self.screen.write_text(
            'login = frame {\n  meta: {code: "frontend/Login.tsx#Login", syncedCommit: "000000000000"},\n}\n')
        git(self.repo, "add", ".")
        git(self.repo, "commit", "-q", "-m", "frontend: login")
        self.first = git(self.repo, "rev-parse", "HEAD")
        self.manifest = self.design_dir / "sync.json"
        self.manifest.write_text(json.dumps({"schema": 1, "designs": {
            "screens/login.elyx": {"sources": ["frontend/Login.tsx"], "commit": self.first}}}))

    def tearDown(self):
        self.tmp.cleanup()

    def run_cli(self, *args):
        return subprocess.run([sys.executable, str(Path(ds.__file__)), *args], cwd=self.repo,
                              capture_output=True, text=True)

    def test_stamp_then_check_is_clean(self):
        self.assertEqual(self.run_cli("stamp", "--all").returncode, 0)
        result = self.run_cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn(f'syncedCommit: "{self.first[:12]}"', self.screen.read_text())

    def test_frontend_commit_without_design_update_fails_check(self):
        self.run_cli("stamp", "--all")
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 2;\n")
        git(self.repo, "commit", "-qam", "frontend: change login")
        result = self.run_cli("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("screens/login.elyx", result.stdout)
        self.assertIn("stale", result.stdout)

    def test_restamping_after_the_update_clears_the_failure(self):
        self.run_cli("stamp", "--all")
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 2;\n")
        git(self.repo, "commit", "-qam", "frontend: change login")
        second = git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(self.run_cli("stamp", "screens/login.elyx").returncode, 0)
        self.assertEqual(self.run_cli("check").returncode, 0)
        recorded = json.loads(self.manifest.read_text())["designs"]["screens/login.elyx"]["commit"]
        self.assertEqual(recorded, second)

    def test_check_against_an_older_revision(self):
        self.run_cli("stamp", "--all")
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 2;\n")
        git(self.repo, "commit", "-qam", "frontend: change login")
        self.assertEqual(self.run_cli("check", "--rev", self.first).returncode, 0)

    def test_quiet_check_prints_nothing_for_an_in_sync_design_with_local_edits(self):
        self.run_cli("stamp", "--all")
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 3;\n")
        result = self.run_cli("check", "--quiet")
        self.assertEqual((result.returncode, result.stdout), (0, ""))

    def test_commit_from_another_branch_is_broken(self):
        git(self.repo, "checkout", "-qb", "side")
        (self.repo / "frontend/Login.tsx").write_text("export const Login = 9;\n")
        git(self.repo, "commit", "-qam", "side change")
        side = git(self.repo, "rev-parse", "HEAD")
        git(self.repo, "checkout", "-q", "main")
        self.manifest.write_text(json.dumps({"schema": 1, "designs": {
            "screens/login.elyx": {"sources": ["frontend/Login.tsx"], "commit": side}}}))
        self.screen.write_text(self.screen.read_text().replace("000000000000", side[:12]))
        result = self.run_cli("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("not in the checked history", result.stdout)

    def test_design_file_missing_from_the_manifest_fails_check(self):
        self.run_cli("stamp", "--all")
        (self.design_dir / "screens/new.elyx").write_text("new = frame {\n}\n")
        result = self.run_cli("check")
        self.assertEqual(result.returncode, 1)
        self.assertIn("screens/new.elyx", result.stdout)

    def test_unknown_design_in_stamp_is_a_usage_error(self):
        self.assertEqual(self.run_cli("stamp", "screens/nope.elyx").returncode, 2)


if __name__ == "__main__":
    unittest.main()
