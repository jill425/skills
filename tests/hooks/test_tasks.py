"""scripts/tasks.py 的回歸案例：驗收結果的判讀、狀態推導、讀專案 CLAUDE.md 的〈Task 單〉宣告，
以及 local-files 專案的 list／cleanup／prune-decisions。"""
import importlib.util
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "scripts/tasks.py"
spec = importlib.util.spec_from_file_location("tasks", SCRIPT)
tasks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tasks)

PASSED = "## 驗收結果\n\n驗收版本：`0a1b2c3`\n\n- [x] a — ok\n- [x] b — ok\n\n**全條通過：完成。**\n\n**部署後確認（不影響判定）**\n- [ ] 〔部署後〕c\n"
FAILED = "## 驗收結果\n\n第 2 輪，驗收版本 4d5e6f7（本機 HEAD）\n\n- [x] a — ok\n- [ ] b — 未過：期望 1 實際 2\n"


@pytest.mark.parametrize("body,want", [
    (PASSED, ("完成", "0a1b2c3")),
    (FAILED, ("未過", "4d5e6f7")),
    ("## 驗收結果\n\n- [x] a — ok\n", ("完成", None)),
    ("## 驗收結果\n\n⚠ 驗收標準需人工確認：第 2 條\n", ("需人工確認", None)),
], ids=["passed-with-post-deploy-list", "failed", "no-version", "needs-a-human"])
def test_reads_the_verdict_and_version_of_a_result(body, want):
    assert tasks.parse_verdict(body) == want


@pytest.mark.parametrize("branch,request_open,verdict,version,head,want", [
    (False, False, None, None, None, ("待辦", [])),
    (True, False, None, None, "aaa1111", ("執行中", [])),
    (True, True, None, None, "aaa1111", ("待測", [])),
    (True, True, "未過", "aaa1111", "aaa1111222", ("修正重做", [])),
    (True, True, "未過", "aaa1111", "bbb2222", ("待測", [])),
    (True, True, "未過", None, "bbb2222", ("修正重做", [])),
    (True, True, "完成", "aaa1111", "aaa1111", ("完成", [])),
    (True, True, "完成", "aaa1111", "bbb2222", ("完成", ["完成後分支又有 commit"])),
    (True, True, "需人工確認", None, "aaa1111", ("待測", ["驗收標準需人工確認"])),
], ids=["todo", "in-progress", "in-review", "rework", "fixed-and-resubmitted", "failed-without-version", "done",
        "done-then-moved", "needs-a-human"])
def test_derives_the_state_of_an_issue(branch, request_open, verdict, version, head, want):
    assert tasks.derive_state(branch, request_open, verdict, version, head) == want


def test_reads_dependencies_from_the_last_line():
    assert tasks.depends_on("## 背景\n...\n\nDepends on #81, #82") == ["81", "82"]
    assert tasks.depends_on("## 背景\n相依 #82") == []


def declare(*values, title="Task 單"):
    """專案 CLAUDE.md 的內容：一節 `## <title>`，底下每個值一行宣告。"""
    return f"# proj\n\n## {title}\n\n" + "".join(f"- 後端：`{v}`\n" for v in values)


def ticket(n, status, deps="[]", extra="", body=""):
    return f"---\nid: {n}\ntitle: 做第 {n} 件事\nstatus: {status}\ndependencies: {deps}\n{extra}---\n\n## 背景\nx\n\n## Test 方法\n- [ ] a\n{body}"


@pytest.fixture
def project(tmp_path):
    repo = (tmp_path / "proj").resolve()
    (repo / "tasks").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(repo)], check=True)
    (repo / "CLAUDE.md").write_text(declare("local-files"))
    (repo / "tasks/task-1-a.md").write_text(ticket(1, "Verified"))
    (repo / "tasks/task-2-b.md").write_text(ticket(2, "Not started", "[1]"))
    (repo / "tasks/task-3-c.md").write_text(ticket(3, "Not started", "[2]"))
    (repo / "tasks/task-4-d.md").write_text(ticket(4, "Verified", body="- [ ] 〔部署後〕在部署的環境重跑探針\n"))
    (repo / "tasks/task-5-e.md").write_text(ticket(5, "Not started", extra="kind: goal\n"))
    (repo / "tasks/task-6-f.md").write_text(ticket(6, "Not started", body="\n## 執行備註\n\n### 續做錨點\n要人在正式環境跑腳本。\n"))

    def run(*args, cwd=repo):
        done = subprocess.run([sys.executable, str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True)
        return done.returncode, done.stdout + done.stderr

    run.repo = repo
    return run


def row(out, n):
    return next(line for line in out.splitlines() if line.startswith(f"| #{n} "))


def test_lists_local_tickets_with_state_and_what_can_start(project):
    code, out = project("list")
    assert code == 0, out
    assert not any(line.startswith("| #1 ") for line in out.splitlines())
    assert "| 待辦 | 是 | #1 |" in row(out, 2)
    assert "| 待辦 |  | #2（未完成） |" in row(out, 3)
    assert "待部署後確認" in row(out, 4)
    assert "目標單" in row(out, 5) and "| 待辦 |  |" in row(out, 5)
    assert "卡住" in row(out, 6) and "| 待辦 |  |" in row(out, 6)
    assert "| #1 | 完成 |" in project("list", "--all")[1]


def test_cleanup_lists_but_does_not_delete(project):
    locks = project.repo / ".git/jill425"
    locks.mkdir()
    for n in (1, 2):
        (locks / f"task-{n}.lock").write_text("t\tmain\ts1\n")
    old = time.time() - 3 * 3600
    os.utime(locks / "task-2.lock", (old, old))
    (locks / "task-3.lock").write_text("t\tmain\ts1\n")
    code, out = project("cleanup")
    assert code == 0, out
    assert "task-1.lock" in out and "單已關閉" in out and "task-2.lock" in out and "task-3.lock" not in out
    assert all((locks / f"task-{n}.lock").exists() for n in (1, 2, 3))


def test_prune_decisions_keeps_open_tickets_and_unnumbered_rows(project):
    log = project.repo / ".git/jill425/decisions.tsv"
    log.parent.mkdir()
    log.write_text("時間\t單號\t角色\t決定\n" + "".join(f"t\t{n}\tdev\tx\n" for n in ("1", "2", "-", "1,2", "4")))
    assert "決策紀錄 2 列" in project("cleanup", "--decisions")[1]
    assert "會刪 2 列（單 #1、#4）" in project("prune-decisions", "--dry-run")[1]
    assert len(log.read_text().splitlines()) == 6
    project("prune-decisions")
    assert [line.split("\t")[1] for line in log.read_text().splitlines()[1:]] == ["2", "-", "1,2"]


def test_stops_on_a_backend_it_does_not_support(project):
    (project.repo / "CLAUDE.md").write_text(declare("github-issues"))
    code, out = project("list")
    assert code == tasks.UNSUPPORTED and "github-issues" in out


VALUES = ("`github-issues`", "`gitlab-issues`", "`local-files`")


@pytest.mark.parametrize("claude_md,told", [
    (None, ("CLAUDE.md", "## Task 單")),
    ("# proj\n", ("CLAUDE.md", "## Task 單")),
    (declare("local-files", title="其他"), ("CLAUDE.md", "## Task 單")),
    (declare("local-files", title="Task 單位"), ("CLAUDE.md", "## Task 單")),
    (declare("local-files", title="Task 單\u3000"), ("CLAUDE.md", "## Task 單")),
    (declare("jira"), VALUES),
    (declare("local-files", "gitlab-issues"), VALUES),
    (declare(), VALUES),
    ("## Task 單\n\n- 後端：local-files\n", VALUES),
    ("## Task 單\n\n- 後端:`local-files`\n", VALUES),
    ("## Task 單\n\n- 後端：`local-files`（暫時）\n", VALUES),
    ("## Task 單\n\n  - 後端：`local-files`\n", VALUES),
    ("## Task 單\n\n目前是 - 後端：`local-files`\n", VALUES),
], ids=["no-file", "no-section", "line-under-another-heading", "longer-heading", "fullwidth-space-after-heading", "unknown-value", "two-lines", "no-line", "no-backticks",
        "half-width-colon", "text-after-the-value", "indented-line", "text-before-the-line"])
def test_stops_and_says_what_to_write_when_the_declaration_is_missing_or_invalid(project, claude_md, told):
    (project.repo / "CLAUDE.md").unlink()
    if claude_md is not None:
        (project.repo / "CLAUDE.md").write_text(claude_md)
    code, out = project("list")
    assert code == 1 and all(word in out for word in told), out
    assert "| #2 |" not in out and "Traceback" not in out


@pytest.mark.parametrize("claude_md", [
    declare("local-files").replace("\n", "\r\n"),
    "## Task 單  \n- 後端：`local-files` \t\n",
    declare("local-files") + "\n### 備註\n\n說明。\n\n## 其他\n\n- 後端：`jira`\n",
    "## Task 單\n\n### 細節\n\n- 後端：`local-files`\n",
    b"# p \xe9\n\n" + declare("local-files").encode(),
], ids=["crlf", "trailing-whitespace", "section-ends-at-the-next-heading", "line-under-a-subheading", "stray-non-utf8-byte"])
def test_reads_the_declaration_up_to_the_next_heading(project, claude_md):
    (project.repo / "CLAUDE.md").write_bytes(claude_md if isinstance(claude_md, bytes) else claude_md.encode())
    code, out = project("list")
    assert code == 0 and "| 待辦 | 是 | #1 |" in row(out, 2), out


def test_a_worktree_reads_the_declaration_of_the_main_checkout(project, tmp_path):
    """宣告剛補上、還沒 commit 時，從舊 commit 切出的 worktree 裡沒有這一節。"""
    git = ["git", "-C", str(project.repo), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c", "core.hooksPath=/dev/null"]
    subprocess.run([*git, "add", "tasks"], check=True)
    subprocess.run([*git, "commit", "-q", "-m", "chore: init"], check=True)
    worktree = tmp_path / "wt"
    subprocess.run([*git, "worktree", "add", "-q", str(worktree)], check=True, capture_output=True)
    assert not (worktree / "CLAUDE.md").exists()
    code, out = project("list", cwd=worktree)
    assert code == 0 and "| 待辦 | 是 | #1 |" in row(out, 2), out


def test_an_anchor_marks_a_ticket_stuck_only_while_it_has_not_started():
    assert tasks.stuck_flags("待辦", True) == ["卡住（見續做錨點）"]
    assert tasks.stuck_flags("執行中", True) == []
    assert tasks.stuck_flags("待辦", False) == []
