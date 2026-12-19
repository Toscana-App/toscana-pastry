"""backend/dev.sh starts the API locally as ENVIRONMENT=dev unless told otherwise."""

import os
import stat
import subprocess
from pathlib import Path

import pytest

DEV_SCRIPT = Path(__file__).resolve().parents[2] / "dev.sh"


@pytest.fixture
def fake_uv(tmp_path: Path) -> Path:
    """A `uv` on PATH that prints the ENVIRONMENT it was started with."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    uv = bin_dir / "uv"
    uv.write_text('#!/bin/sh\necho "ENVIRONMENT=${ENVIRONMENT:-unset}"\n')
    uv.chmod(uv.stat().st_mode | stat.S_IEXEC)
    return bin_dir


def _run(fake_uv: Path, **env: str) -> str:
    base = {k: v for k, v in os.environ.items() if k != "ENVIRONMENT"}
    base["PATH"] = f"{fake_uv}{os.pathsep}{base['PATH']}"
    result = subprocess.run(
        ["sh", str(DEV_SCRIPT)],
        env={**base, **env},
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout.strip()


def test_dev_script_defaults_to_dev(fake_uv):
    assert _run(fake_uv) == "ENVIRONMENT=dev"


def test_dev_script_keeps_an_explicit_environment(fake_uv):
    assert _run(fake_uv, ENVIRONMENT="prod") == "ENVIRONMENT=prod"
