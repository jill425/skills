"""scripts/task-lock.sh 的回歸案例：同一個 session 重入、別的 session 被擋、同時搶只有一方拿到、過期的鎖可以接手。"""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
LOCK = REPO / "scripts/task-lock.sh"
SHELLS = sorted({p for p in ("/bin/bash", shutil.which("bash")) if p and Path(p).exists()})


@pytest.fixture(params=SHELLS)
def lock(request, tmp_path):
    subprocess.run(["git", "init", "-q", "-b", "main", str(tmp_path)], check=True)

    def run(action, ticket="5", owner=None):
        env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ID"}
        if owner:
            env["CLAUDE_CODE_SESSION_ID"] = owner
        return subprocess.run([request.param, LOCK, action, ticket], cwd=tmp_path, env=env, capture_output=True, text=True).returncode

    run.file = tmp_path / ".git/jill425/task-5.lock"
    run.spawn = lambda owner: subprocess.Popen(
        [request.param, LOCK, "acquire", "5"], cwd=tmp_path, env={**os.environ, "CLAUDE_CODE_SESSION_ID": owner},
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return run


def test_same_session_can_acquire_again_and_another_cannot(lock):
    assert lock("acquire", owner="s1") == 0
    assert lock("acquire", owner="s1") == 0
    assert lock("acquire", owner="s2") == 1


def test_check_reports_a_live_lock_even_to_its_owner(lock):
    assert lock("check", owner="s1") == 0
    lock("acquire", owner="s1")
    assert lock("check", owner="s1") == 1


def test_without_a_session_id_a_live_lock_always_blocks(lock):
    assert lock("acquire") == 0
    assert lock("acquire") == 1


def test_lock_written_without_an_owner_blocks_everyone(lock):
    lock.file.parent.mkdir(parents=True)
    lock.file.write_text("2026-01-01T00:00:00+0800\tmain\n")
    assert lock("acquire", owner="s1") == 1


def test_only_one_of_two_simultaneous_sessions_gets_the_lock(lock):
    for _ in range(15):
        lock("release")
        a, b = lock.spawn("s1"), lock.spawn("s2")
        assert sorted([a.wait(), b.wait()]) == [0, 1]


def test_an_expired_lock_can_be_taken_over(lock):
    lock("acquire", owner="s1")
    old = time.time() - 3 * 3600
    os.utime(lock.file, (old, old))
    assert lock("acquire", owner="s2") == 0
    assert lock("acquire", owner="s1") == 1


def test_release_leaves_another_sessions_live_lock(lock):
    lock("acquire", owner="s1")
    assert lock("release", owner="s2") == 1
    assert lock.file.exists()
    assert lock("release", owner="s1") == 0
    assert not lock.file.exists()


def test_touch_needs_a_lock(lock):
    assert lock("touch", owner="s1") == 1
    lock("acquire", owner="s1")
    assert lock("touch", owner="s1") == 0
