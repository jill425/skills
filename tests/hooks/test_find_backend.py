"""scripts/find-backend.sh 的回歸案例：結束碼 0／1／2／3，worktree 裡查得到主目錄那一列，remote 換個寫法也查得到。"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
FIND = REPO / "scripts/find-backend.sh"
SHELLS = sorted({p for p in ("/bin/bash", shutil.which("bash")) if p and Path(p).exists()})
REMOTE = "git@host.example:grp/proj.git"


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "-c", "core.hooksPath=/dev/null", *args], check=True, capture_output=True)


@pytest.fixture(params=SHELLS)
def find(request, tmp_path):
    registry = tmp_path / "projects.md"

    def run(cwd, rows=None):
        if rows is not None:
            registry.write_text("| 專案 | 後端 | 備註 |\n|---|---|---|\n" + "".join(f"| `{k}` | `{b}` | x |\n" for k, b in rows))
        done = subprocess.run([request.param, FIND], cwd=cwd, env={**os.environ, "JILL425_REGISTRY": str(registry)},
                              capture_output=True, text=True)
        return done.returncode, done.stdout
    return run


@pytest.fixture
def repo(tmp_path):
    path = (tmp_path / "proj").resolve()
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    git(path, "commit", "-q", "--allow-empty", "-m", "chore: base")
    return path


def test_exit_codes(find, repo):
    assert find(repo)[0] == 3
    assert find(repo, [(f"{repo}-other", "local-files")])[0] == 1
    code, out = find(repo, [(f"{repo}-other", "gitlab-issues"), (str(repo), "local-files")])
    assert code == 0 and "local-files" in out and "gitlab-issues" not in out
    assert find(repo, [(str(repo), "local-files"), (str(repo), "gitlab-issues")])[0] == 2


def test_a_worktree_finds_the_row_keyed_by_the_main_checkout(find, repo, tmp_path):
    worktree = tmp_path / "wt"
    git(repo, "worktree", "add", "-q", "--detach", str(worktree), "HEAD")
    assert find(worktree, [(str(repo), "local-files")])[0] == 0


@pytest.mark.parametrize("url", [
    REMOTE, "https://host.example/grp/proj.git", "git@host.example:grp/proj", "ssh://git@host.example/grp/proj.git",
    "https://host.example/grp/proj/",
])
def test_the_same_remote_written_another_way_is_found(find, repo, url):
    git(repo, "remote", "add", "origin", url)
    assert find(repo, [(REMOTE, "gitlab-issues"), ("git@host.example:grp/proj2.git", "local-files")])[0] == 0


def test_a_different_project_on_the_same_host_is_not_found(find, repo):
    git(repo, "remote", "add", "origin", "git@host.example:grp/pro.git")
    assert find(repo, [(REMOTE, "gitlab-issues")])[0] == 1


def test_a_row_keyed_through_a_symlink_is_found(find, repo, tmp_path):
    """macOS 的 mktemp 給的是 /var/…，git 回的是 /private/var/…：登記時寫的是前者。"""
    link = tmp_path / "link"
    link.symlink_to(repo)
    assert find(repo, [(str(link), "local-files")])[0] == 0
