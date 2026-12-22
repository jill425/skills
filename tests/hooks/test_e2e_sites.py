"""tests/e2e 場地腳本的回歸案例：setup 把後端宣告寫進場地的 CLAUDE.md、不寫家目錄；cleanup 只刪 setup 建的場地。"""
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CLEANUP = REPO / "tests/e2e/cleanup.sh"


def files_under(path):
    return [str(p.relative_to(path)) for p in path.rglob("*") if p.is_file()]


@pytest.fixture(params=["tests/e2e/setup.sh", "tests/e2e/large/setup.sh", "tests/e2e/goal/setup.sh"])
def site(request, tmp_path):
    home = tmp_path / "home"
    home.mkdir()

    def run(*command, cwd=None):
        return subprocess.run([str(c) for c in command], cwd=cwd, env={**os.environ, "HOME": str(home)}, capture_output=True, text=True)

    run.path, run.home = tmp_path / "site", home
    done = run(REPO / request.param, run.path)
    assert done.returncode == 0, done.stderr
    return run


def test_setup_declares_the_backend_in_the_site_and_writes_nothing_under_home(site):
    assert files_under(site.home) == []
    listed = site(sys.executable, REPO / "scripts/tasks.py", "list", cwd=site.path)
    assert listed.returncode == 0 and "| #1 | 待辦 |" in listed.stdout, listed.stdout + listed.stderr
    assert site("git", "status", "--porcelain", cwd=site.path).stdout == ""


def test_cleanup_removes_a_site_and_refuses_any_other_directory(site, tmp_path):
    plain = tmp_path / "not-a-site"
    plain.mkdir()
    repo = tmp_path / "some-repo"
    assert site("git", "init", "-q", repo).returncode == 0
    inside = site.path / "inside-the-site"
    inside.mkdir()
    for other in (plain, repo, inside):
        (other / "keep.txt").write_text("x")
        assert site(CLEANUP, other).returncode == 1
        assert (other / "keep.txt").exists()
    assert site(CLEANUP, site.path).returncode == 0
    assert not site.path.exists()
    assert files_under(site.home) == []
