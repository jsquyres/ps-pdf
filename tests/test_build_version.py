"""Tests for the desktop app's version (desktop/build.py)."""

import importlib.util
import shutil
import subprocess
from pathlib import Path

import pytest

BUILD_PY = Path(__file__).resolve().parent.parent / "desktop" / "build.py"


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location("build", BUILD_PY)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("tag, last_tag, pr, expected", [
    ("v1.2.0", "v1.2.0", "", ("1.2.0", "Version 1.2.0")),
    ("", "", "", ("dev-a6b9a12", "Development build (a6b9a12)")),
    ("", "v1.2.0", "",
     ("dev-a6b9a12", "Development build after 1.2.0 (a6b9a12)")),
    ("", "", "10",
     ("dev-pr10-a6b9a12", "Development build (PR #10, a6b9a12)")),
    ("", "v1.2.0", "10",
     ("dev-pr10-a6b9a12",
      "Development build after 1.2.0 (PR #10, a6b9a12)")),
])
def test_version_names(build, tag, last_tag, pr, expected):
    assert build.version_names(tag, last_tag, "a6b9a12", pr) == expected


@pytest.fixture
def repo(build, tmp_path, monkeypatch):
    """An empty git repo, as build.py's ROOT; commit() makes a commit
    there, and returns its short hash."""
    if not shutil.which("git"):
        pytest.skip("git is not installed")
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.delenv("SOURCE_COMMIT", raising=False)
    monkeypatch.delenv("PR_NUMBER", raising=False)

    def git(*args):
        identity = ["-c", "user.name=Test",
                    "-c", "user.email=test@example.com"]
        return subprocess.run(
            ["git", *identity, *args], cwd=tmp_path, check=True,
            capture_output=True, text=True).stdout.strip()

    def commit():
        git("commit", "--allow-empty", "-q", "-m", "A commit")
        return git("rev-parse", "--short", "HEAD")

    git("init", "-q")
    return git, commit


def test_build_version_from_git(build, repo, monkeypatch):
    git, commit = repo
    first = commit()
    assert build.build_version() == (
        f"dev-{first}", f"Development build ({first})")

    git("tag", "v1.0.0")
    assert build.build_version() == ("1.0.0", "Version 1.0.0")

    second = commit()
    assert build.build_version() == (
        f"dev-{second}", f"Development build after 1.0.0 ({second})")

    # A pull request build, of the first commit
    monkeypatch.setenv("SOURCE_COMMIT", git("rev-parse", first))
    monkeypatch.setenv("PR_NUMBER", "10")
    assert build.build_version() == ("1.0.0", "Version 1.0.0")
    git("tag", "-d", "v1.0.0")
    assert build.build_version() == (
        f"dev-pr10-{first}", f"Development build (PR #10, {first})")
