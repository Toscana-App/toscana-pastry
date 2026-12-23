#!/usr/bin/env bash
# Claude Code PreToolUse hook (matcher: Bash): block git commit/push that would
# publish a secret. Claude Code blocks only on exit 2 and shows stderr to Claude.
input="$(cat)"
grep -qE '\bgit\b[^;&|"]*\b(commit|push)\b' <<<"$input" || exit 0
git rev-parse --git-dir >/dev/null 2>&1 || exit 0

pattern='(^|[^A-Za-z0-9_-])(sk-[A-Za-z0-9_-]{20,}|AIza[0-9A-Za-z_-]{30,}|xox[abprs]-[0-9A-Za-z-]{10,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[0-9A-Z]{16})|-----BEGIN [A-Z ]*PRIVATE KEY-----'

# Added lines only, so that removing a secret is allowed. The hook runs before
# the command, so a chained "git add ... && git commit" has staged nothing yet:
# look at the whole working tree, untracked files and unpushed commits.
added_lines() {
  git diff HEAD -U0 --no-color 2>/dev/null
  git diff --cached -U0 --no-color 2>/dev/null
  git ls-files --others --exclude-standard -z 2>/dev/null |
    xargs -0 -r sed 's/^/+/' 2>/dev/null
  git log -p -U0 --no-color --format= HEAD --not --remotes 2>/dev/null
}

if added_lines | grep -a '^+' | cut -c2- | grep -qaE -e "$pattern"; then
  echo "Blocked: potential secret detected in the changes to commit or push. Remove it (and rotate it if it was ever pushed), then retry." >&2
  exit 2
fi
exit 0
