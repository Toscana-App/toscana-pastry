"""Tests for validate-bash.sh, the PreToolUse hook that stops secrets from being committed or pushed.

Run: python3 -m unittest discover -s .claude/hooks
"""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path

HOOK = Path(__file__).resolve().parent / "validate-bash.sh"
# Built at runtime so this file never contains something that looks like a secret.
SECRET = "ghp_" + "a1B2" * 9
BLOCK = 2  # the only exit code with which a Claude Code hook blocks the tool call


class ValidateBashTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.repo = base / "repo"
        self.git("init", "-q", "--bare", str(base / "remote.git"), cwd=base)
        self.git("init", "-q", "-b", "main", str(self.repo), cwd=base)
        self.git("config", "user.email", "t@t")
        self.git("config", "user.name", "t")
        self.git("remote", "add", "origin", str(base / "remote.git"))
        self.write("app.ts", "export const a = 1;\n")
        self.git("add", ".")
        self.git("commit", "-qm", "init")
        self.git("push", "-q", "origin", "main")

    def tearDown(self):
        self.tmp.cleanup()

    def git(self, *args, cwd=None):
        subprocess.run(["git", *args], cwd=cwd or self.repo, check=True, capture_output=True)

    def write(self, name, text):
        (self.repo / name).write_text(text)

    def run_hook(self, command):
        payload = json.dumps({"tool_name": "Bash", "tool_input": {"command": command}})
        return subprocess.run(["bash", str(HOOK)], cwd=self.repo, input=payload,
                              capture_output=True, text=True)

    def test_blocks_commit_of_a_staged_secret_without_echoing_it(self):
        self.write("app.ts", f'const t = "{SECRET}";\n')
        self.git("add", ".")
        result = self.run_hook("git commit -m x")
        self.assertEqual(result.returncode, BLOCK)
        self.assertNotIn(SECRET, result.stdout + result.stderr)
        self.assertIn("secret", result.stderr.lower())

    def test_blocks_when_add_and_commit_are_chained(self):
        self.write("new.env", f"TOKEN={SECRET}\n")
        self.assertEqual(self.run_hook("git add new.env && git commit -m x").returncode, BLOCK)

    def test_blocks_push_of_a_committed_secret(self):
        self.write("app.ts", f'const t = "{SECRET}";\n')
        self.git("commit", "-qam", "leak")
        self.assertEqual(self.run_hook("git push origin main").returncode, BLOCK)

    def test_blocks_private_keys(self):
        self.write("k.pem", "-----BEGIN RSA " + "PRIVATE KEY-----\n")
        self.assertEqual(self.run_hook("git commit -am x").returncode, BLOCK)

    def test_ignores_commands_that_do_not_publish(self):
        self.write("app.ts", f'const t = "{SECRET}";\n')
        self.git("add", ".")
        self.assertEqual(self.run_hook("git reset app.ts").returncode, 0)
        self.assertEqual(self.run_hook("npm test").returncode, 0)

    def test_allows_words_that_merely_contain_sk_dash(self):
        self.write("app.ts", 'const c = "task-list-item-with-a-long-class-name ask-matt disk-usage";\n')
        self.assertEqual(self.run_hook("git commit -am x").returncode, 0)

    def test_allows_removing_a_secret(self):
        self.write("app.ts", f'const t = "{SECRET}";\n')
        self.git("commit", "-qam", "leak")
        self.git("push", "-q", "origin", "main")
        self.write("app.ts", "export const a = 2;\n")
        self.assertEqual(self.run_hook("git commit -am clean").returncode, 0)


if __name__ == "__main__":
    unittest.main()
