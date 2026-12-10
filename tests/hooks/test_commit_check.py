"""hooks/commit-check.sh 的回歸案例。
PostToolUse：commit 之後，看它放行（0）還是要 agent 改訊息（2）。PreToolUse：大範圍的 stage 在登記過的專案被擋。
兩者都只管登記表查得到的專案。"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CHECK = REPO / "hooks/commit-check.sh"
SHELLS = sorted({p for p in ("/bin/bash", shutil.which("bash")) if p and Path(p).exists()})


def git(cwd, *args):
    subprocess.run(["git", "-C", str(cwd), "-c", "user.name=t", "-c", "user.email=t@example.com",
                    "-c", "core.hooksPath=/dev/null", *args], check=True, capture_output=True)


@pytest.fixture(params=SHELLS)
def check(request, tmp_path):
    repo = tmp_path / "my repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")

    registry = tmp_path / "projects.md"
    registry.write_text(f"| 專案 | 後端 | 備註 |\n|---|---|---|\n| `{repo.resolve()}` | `local-files` | x |\n")

    def run(command, message=None, cwd=None, event="PostToolUse", registered=True, **extra):
        if message is not None:
            git(repo, "commit", "-q", "--allow-empty", "-m", message)
        payload = {"hook_event_name": event, "tool_name": "Bash", "tool_input": {"command": command}, "cwd": str(cwd or repo)}
        env = {k: v for k, v in os.environ.items() if not k.startswith("JILL425_")}
        env["JILL425_REGISTRY"] = str(registry if registered else tmp_path / "none.md")
        env["TMPDIR"] = "/var/folders/xx/T/"
        env.update(extra)
        done = subprocess.run([request.param, CHECK], input=json.dumps(payload), env=env, capture_output=True, text=True)
        if event == "PostToolUse":
            return done.returncode
        assert done.returncode == 0, done.stderr
        return json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] if done.stdout.strip() else "pass"

    run.repo = repo
    return run


@pytest.mark.parametrize("message", [
    "feat(calc): add mul", "#12 fix: handle empty input", "chore: bump version", "refactor(task-plan)!: drop step",
    "Merge branch 'x' into 'main'",
])
def test_passes_messages_in_the_contract_format(check, message):
    assert check("git commit -m x", message) == 0


@pytest.mark.parametrize("message", [
    "feat calc", "Fix typo in readme", "feat(task_plan): add step", "feat(Calc): add mul", "feat: " + "x" * 70,
    "feat: add mul\n\nCo-Authored-By: A <a@example.com>", "feat: a\n\nline two\nline three",
])
def test_reports_messages_that_break_the_contract(check, message):
    assert check("git commit -m x", message) == 2


@pytest.mark.parametrize("command", [
    'cd "{repo}" && git commit -m x', "cd '{repo}' && git commit -m x", 'git -C "{repo}" commit -m x',
    "git -c user.name=x commit -m x", "GIT_AUTHOR_NAME=x git commit -m x", "git add a.txt\ngit commit -m x",
])
def test_finds_the_commit_however_the_command_is_spelled(check, tmp_path, command):
    cwd = tmp_path if "{repo}" in command else None
    assert check(command.format(repo=check.repo), "Fix typo in readme", cwd=cwd) == 2


@pytest.mark.parametrize("command", [
    'echo "remember to git commit later"', "grep -rn 'git commit' docs", "git log --grep commit", "git status",
])
def test_ignores_commands_that_only_mention_a_commit(check, command):
    assert check(command, "Fix typo in readme") == 0


def test_passes_when_the_repo_has_no_commit_yet(check):
    assert check("git commit -m 'feat: x'") == 0


def test_leaves_projects_outside_the_registry_alone(check):
    assert check("git commit -m x", "Fix typo in readme", registered=False) == 0
    assert check("git add -A", event="PreToolUse", registered=False) == "pass"


@pytest.mark.parametrize("command", [
    "git add -A", "git add --all", "git add .", "git add -u", "git add -A && git commit -m 'feat: x'", "git add ./",
    "git add src/ . ", "git commit -am 'feat: x'", "git commit -a -m 'feat: x'", "git commit --all -m 'feat: x'",
    'cd "{repo}" && git add -A', 'git -C "{repo}" add .', "git add :/",
])
def test_denies_staging_everything_in_a_registered_project(check, tmp_path, command):
    cwd = tmp_path if "{repo}" in command else None
    assert check(command.format(repo=check.repo), event="PreToolUse", cwd=cwd) == "deny"


@pytest.mark.parametrize("command", [
    "git add src/calc.py tests/test_calc.py", "git add src/", "git add -p src/calc.py", "git commit -m 'feat: add -a flag'",
    "git commit --amend -m 'feat: x'", "git commit --allow-empty -m 'chore: x'", 'echo "git add -A"', "git status",
    "git add -N src/new.py",
])
def test_passes_staging_by_path(check, command):
    assert check(command, event="PreToolUse") == "pass"


def test_stage_check_skips_temp_dirs_and_can_be_turned_off(check, tmp_path):
    assert check("git add -A", event="PreToolUse", TMPDIR=str(check.repo.parent)) == "pass"
    link = tmp_path.parent / (tmp_path.name + "-link")
    link.symlink_to(check.repo.parent)
    assert check("git add -A", event="PreToolUse", TMPDIR=str(link)) == "pass"
    assert check("git add -A", event="PreToolUse", JILL425_STAGE_CHECK="off") == "pass"


def test_hooks_json_runs_the_check_before_and_after_bash():
    hooks = json.loads((REPO / "hooks/hooks.json").read_text())["hooks"]
    for event in ("PreToolUse", "PostToolUse"):
        assert any(e["matcher"] == "Bash" and any("commit-check.sh" in h["command"] for h in e["hooks"]) for e in hooks[event]), event
