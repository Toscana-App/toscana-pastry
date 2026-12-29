import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
HOOK = REPO / ".githooks" / "pre-commit"
CLEAN = "VALUE = 1\n"
ONE_VIOLATION = "import os\n"
TWO_VIOLATIONS = "import os\nimport sys\n"


class HookRepo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}

    def git(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            ["git", *args], cwd=self.root, env=self.env, capture_output=True, text=True
        )

    def write(self, path: str, content: str) -> None:
        target = self.root / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)

    def commit(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.git("commit", "-m", "change", *args)

    def seed(self, path: str, content: str) -> None:
        self.write(path, content)
        self.git("add", path)
        assert self.commit("--no-verify").returncode == 0


@pytest.fixture
def repo(tmp_path: Path) -> HookRepo:
    hook_repo = HookRepo(tmp_path)
    hook_repo.git("init", "-q")
    hook_repo.git("config", "user.name", "Test")
    hook_repo.git("config", "user.email", "test@example.com")
    hook_repo.git("config", "core.hooksPath", str(HOOK.parent))
    hook_repo.git("config", "commit.gpgsign", "false")
    config = (REPO / "backend" / "pyproject.toml").read_text()
    hook_repo.seed("backend/pyproject.toml", config)
    ruff_dir = tmp_path / "backend" / ".venv" / "bin"
    ruff_dir.mkdir(parents=True)
    (ruff_dir / "ruff").symlink_to(Path(sys.executable).parent / "ruff")
    return hook_repo


def test_hook_is_executable() -> None:
    assert os.access(HOOK, os.X_OK)


def test_clean_file_is_committed(repo: HookRepo) -> None:
    repo.write("backend/src/a.py", CLEAN)
    repo.git("add", "backend/src")
    result = repo.commit()
    assert result.returncode == 0, result.stderr


def test_new_file_with_a_violation_is_blocked(repo: HookRepo) -> None:
    repo.write("backend/src/a.py", ONE_VIOLATION)
    repo.git("add", "backend/src")
    result = repo.commit()
    assert result.returncode != 0
    assert "F401" in result.stdout + result.stderr


def test_existing_violations_do_not_block_an_edit(repo: HookRepo) -> None:
    repo.seed("backend/src/a.py", ONE_VIOLATION)
    repo.write("backend/src/a.py", ONE_VIOLATION + "\nVALUE = 1\n")
    result = repo.commit("-a")
    assert result.returncode == 0, result.stderr


def test_adding_a_violation_to_an_old_file_is_blocked(repo: HookRepo) -> None:
    repo.seed("backend/src/a.py", ONE_VIOLATION)
    repo.write("backend/src/a.py", TWO_VIOLATIONS)
    assert repo.commit("-a").returncode != 0


def test_staged_content_is_checked_not_the_working_tree(repo: HookRepo) -> None:
    repo.write("backend/src/a.py", ONE_VIOLATION)
    repo.git("add", "backend/src")
    repo.write("backend/src/a.py", CLEAN)
    assert repo.commit().returncode != 0


def test_domain_cannot_import_data(repo: HookRepo) -> None:
    source = "from data.db import get_db\n\nSESSION = get_db\n"
    repo.write("backend/src/domain/a.py", source)
    repo.git("add", "backend/src")
    result = repo.commit()
    assert result.returncode != 0
    assert "TID251" in result.stdout + result.stderr


@pytest.mark.parametrize("path", ["backend/scripts/a.py", "frontend/a.py"])
def test_files_outside_the_scope_are_ignored(repo: HookRepo, path: str) -> None:
    repo.write(path, ONE_VIOLATION)
    repo.git("add", path)
    result = repo.commit()
    assert result.returncode == 0, result.stderr


def test_missing_ruff_blocks_with_the_fix(repo: HookRepo) -> None:
    (repo.root / "backend/.venv/bin/ruff").unlink()
    repo.write("backend/src/a.py", CLEAN)
    repo.git("add", "backend/src")
    result = repo.commit()
    assert result.returncode != 0
    assert "uv sync --frozen" in result.stderr


UNFORMATTED = "VALUE=1\n"


@pytest.mark.parametrize("path", ["backend/src/a.py", "backend/tests/test_a.py"])
def test_unformatted_file_is_blocked(repo: HookRepo, path: str) -> None:
    repo.write(path, UNFORMATTED)
    repo.git("add", path)
    result = repo.commit()
    assert result.returncode != 0
    assert "ruff format" in result.stderr


def test_format_is_checked_on_the_staged_content(repo: HookRepo) -> None:
    repo.write("backend/src/a.py", UNFORMATTED)
    repo.git("add", "backend/src")
    repo.write("backend/src/a.py", CLEAN)
    assert repo.commit().returncode != 0


def test_unformatted_files_outside_the_scope_are_ignored(repo: HookRepo) -> None:
    repo.write("backend/scripts/a.py", UNFORMATTED)
    repo.git("add", "backend/scripts")
    result = repo.commit()
    assert result.returncode == 0, result.stderr
