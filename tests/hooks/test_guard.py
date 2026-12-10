"""hooks/guard.sh 的回歸案例：餵 PreToolUse 的輸入，看它回 ask、deny 還是放行（沒有輸出）。

guard 是絆線，不是安全邊界：ASK 是它該攔的常見寫法；NOT_COVERED 是已知攔不到的寫法，留著是為了讓文件的說法跟實際一致。
macOS 內建的 bash 3.2 與 PATH 上的 bash 都跑一次。
"""
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
GUARD = REPO / "hooks/guard.sh"
SCRATCH = "/private/tmp/claude-502/x/scratchpad"
SHELLS = sorted({p for p in ("/bin/bash", shutil.which("bash")) if p and Path(p).exists()})

ASK = [
    # invariant 4 列的四類，常見寫法
    "rm -rf src", "rm -fr src", "rm -r -f src", "rm --recursive --force src", "rm -rf -- src",
    "sudo rm -rf /var/lib/x", "true && rm -rf src", "cd / && rm -rf ~", "xargs rm -rf < list",
    "git push --force", "git push -f", "git push origin -f main", "git push --force-with-lease",
    "git push origin --delete feat", "git push origin :feat", "git -C . push --force",
    "git reset --hard", "echo hi; git reset --hard", "git reset HEAD~1 --hard",
    "git branch -D feat", "git branch -d feat", "git branch --delete --force feat",
    # 同一件事換個寫法
    "git update-ref -d refs/heads/feat",
    "/bin/rm -rf src", "\\rm -rf src", "(rm -rf src)", "rm -rf $(cat list)", "rm -rf `cat list`", "echo $(rm -rf src)",
    "out=$(git push --force origin main 2>&1)",
    'bash -c "rm -rf src"', "bash -c 'git reset --hard'", 'sh -c "cd x && git reset --hard"',
    "/bin/bash -lc 'git push --force'", 'eval "git reset --hard HEAD~3"', "eval git reset --hard HEAD~3",
    "ssh host 'rm -rf /srv/app'",
    "git push origin +main", "git push -uf origin main", "git push --mirror",
    "git -c core.x=y push --force", "git --git-dir=.git push --force", "/usr/bin/git push --force",
    "git reset --hard$(echo)",
    # 暫存目錄的例外不能用 .. 繞出去，也不能夾帶別的目標
    "rm -rf /tmp/../Users/x/Documents", f"rm -rf {SCRATCH}/../../../../Users/x", "rm -rf /tmp/a src",
    'rm -rf "/tmp/x"/../../Users/x', 'rm -rf "/tmp/my dir"',
    # 整個暫存目錄不是「在暫存目錄裡」
    "rm -rf /tmp", "rm -rf /tmp/", "rm -rf /private/tmp/*", "rm -rf /tmp/.*", f"rm -rf {SCRATCH}", "rm -rf /var/folders/xx/T",
    # 變數只在看得出它的值、而且指到暫存目錄裡時才放行
    "rm -rf $S", 'rm -rf "$DIR"', "S=/home/u/proj && rm -rf $S", "S=/tmp && rm -rf $S", "S=/tmp/x && rm -rf $S/../..",
    "S=/tmp/x; S=/home/u; rm -rf $S", "S=$(pwd) && rm -rf $S", "S=/tmp/x && unset S && rm -rf $S/", "S=$HOME/x && rm -rf $S",
    "S=/tmp/x && rm -rf $S $OTHER", "S=/tmp/x rm -rf $S/", "echo S=/tmp/x && rm -rf $S/",
]

PASS = [
    "ls -la", "git status", "git push", "git push origin main", "git push -u origin feat", "git push --follow-tags",
    "git push origin main:main", "git reset --soft HEAD~1", "git reset HEAD file.txt",
    "git branch -a", "git branch feat", "git checkout -b feat", "git worktree remove --force ../wt",
    "rm file.txt", "rm -r build", "rm -f a.log", "docker run --rm -it img",
    "rm -rf /tmp/x", f"rm -rf {SCRATCH}/atk-1", "rm -rf /var/folders/xx/T/build", "rm -rf /tmp/a /private/tmp/b",
    'rm -rf "/tmp/x"', "rm -rf '/tmp/x'",
    # 同一個指令裡用字面路徑指定、只指定一次的變數，照它的值判斷
    "S=/tmp/rv1 && git worktree add --detach $S/w HEAD && rm -rf $S", 'SP="/tmp/x"; cd repo; rm -rf "$SP"',
    "S=/tmp/x && rm -rf ${S}/sub $S/other", f"W={SCRATCH}/vt-3\nuv run pytest -q\nrm -rf $W",
    # 引號或 Markdown 行內程式碼裡的文字是資料
    "grep -rn 'git push --force' docs", "for c in 'git push --force' '/bin/rm -rf /x'; do echo \"$c\"; done",
    "cat > README.md <<'EOF'\n執行 `rm -rf`、`git push --force`、`git reset --hard` 之前要求確認。\nEOF",
]

NOT_COVERED = [
    "x=rm; $x -rf src", "python3 -c \"import shutil; shutil.rmtree('src')\"", "perl -e 'system(\"rm -rf src\")'",
    "out=`git push --force`",
    "find . -name '*.py' -delete", "git clean -fdx", "git checkout -- .", "git stash drop",
    'psql -c "DROP TABLE t"', 'sqlcmd -S prod -Q "DROP TABLE dbo.Orders"',
]

MCP_ASK = [
    ("mcp__mssql__run_script", {"sql": "DELETE FROM dbo.Orders WHERE id = 1"}),
    ("mcp__MSSQL__run_script", {"sql": "TRUNCATE TABLE dbo.Orders"}),
    ("mcp__mssql__run_script", {"sql": "UPDATE o\nSET qty = 1\nFROM dbo.Orders o"}),
    ("mcp__mssql__run_script", {"sql": "CREATE UNIQUE NONCLUSTERED INDEX ix ON t (a)"}),
    ("mcp__postgres__query", {"sql": "drop table users"}),
    ("mcp__supabase__apply_migration", {"name": "add_t", "query": "CREATE TABLE t (id int)"}),
    ("mcp__plugin_x_sqlite__execute", {"statements": ["SELECT 1", "INSERT INTO t VALUES (1)"]}),
]

MCP_PASS = [
    ("mcp__mssql__read_data", {"query": "SELECT last_update, created_at FROM dbo.Orders"}),
    ("mcp__mssql__describe_table", {"table": "dbo.Orders"}),
    ("mcp__mssql__run_script", {"script": "daily_report"}),
    ("mcp__mssql__read_data", {}),
    # 名稱不帶資料庫引擎的工具不看：文章內容或別種 schema 語法裡出現 SQL 不算
    ("mcp__claude_ai_Notion__notion-create-pages", {"content": "DROP TABLE users;"}),
    ("mcp__claude_ai_Notion__notion-create-database", {"schema": 'CREATE TABLE ("Name" TITLE)'}),
]


@pytest.fixture(params=SHELLS)
def decide(request):
    def run(command=None, *, tool="Bash", tool_input=None, mode="default", guard=None):
        payload = {"tool_name": tool, "tool_input": {"command": command} if tool_input is None else tool_input,
                   "permission_mode": mode, "scratchpad_dir": SCRATCH}
        env = {k: v for k, v in os.environ.items() if k != "JILL425_GUARD"}
        env["TMPDIR"] = "/var/folders/xx/T/"
        if guard:
            env["JILL425_GUARD"] = guard
        done = subprocess.run([request.param, GUARD], input=json.dumps(payload), env=env, capture_output=True, text=True, check=True)
        return json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] if done.stdout.strip() else "pass"
    return run


@pytest.mark.parametrize("command", ASK)
def test_asks_before_destructive_commands(decide, command):
    assert decide(command) == "ask"


@pytest.mark.parametrize("command", PASS)
def test_passes_ordinary_and_temp_dir_commands(decide, command):
    assert decide(command) == "pass"


@pytest.mark.parametrize("command", NOT_COVERED)
def test_known_spellings_it_does_not_catch(decide, command):
    assert decide(command) == "pass"


@pytest.mark.parametrize("tool,tool_input", MCP_ASK)
def test_asks_before_sql_writes_through_database_mcp_tools(decide, tool, tool_input):
    assert decide(tool=tool, tool_input=tool_input) == "ask"


@pytest.mark.parametrize("tool,tool_input", MCP_PASS)
def test_passes_reads_and_non_database_mcp_tools(decide, tool, tool_input):
    assert decide(tool=tool, tool_input=tool_input) == "pass"


def raw(payload):
    env = {k: v for k, v in os.environ.items() if k != "JILL425_GUARD"}
    done = subprocess.run(["bash", GUARD], input=json.dumps(payload), env=env, capture_output=True, text=True, check=True)
    return json.loads(done.stdout)["hookSpecificOutput"]


def test_input_without_tool_name_is_treated_as_bash():
    assert raw({"tool_input": {"command": "git reset --hard"}})["permissionDecision"] == "ask"


def test_deny_mode_refuses_instead_of_asking(decide):
    assert decide("git reset --hard", guard="deny") == "deny"
    assert decide(tool="mcp__mssql__run_script", tool_input={"sql": "DELETE FROM t"}, guard="deny") == "deny"
    assert decide("git status", guard="deny") == "pass"
    assert decide("rm -rf /tmp/x", guard="deny") == "pass"


def test_bypass_permissions_refuses(decide):
    assert decide("git reset --hard", mode="bypassPermissions") == "deny"


def test_reason_tells_what_to_do_when_no_prompt_will_come():
    payload = {"tool_name": "Bash", "tool_input": {"command": "git branch -D feat"}}
    assert "請使用者自己" in raw({**payload, "permission_mode": "bypassPermissions"})["permissionDecisionReason"]
    assert "請使用者自己" not in raw(payload)["permissionDecisionReason"]


def test_off_disables_the_guard(decide):
    assert decide("git reset --hard", guard="off") == "pass"
    assert decide(tool="mcp__mssql__run_script", tool_input={"sql": "DELETE FROM t"}, guard="off") == "pass"


def test_reason_names_what_was_detected():
    reason = raw({"tool_name": "Bash", "tool_input": {"command": "git branch -D feat"}})["permissionDecisionReason"]
    assert "invariant 4" in reason and "刪分支" in reason and "git branch -D feat" in reason
    reason = raw({"tool_name": "mcp__mssql__run_script", "tool_input": {"sql": "DELETE FROM t"}})["permissionDecisionReason"]
    assert "正式環境只讀" in reason and "mcp__mssql__run_script" in reason


def test_hooks_json_routes_bash_and_mcp_tools_to_the_guard():
    entries = json.loads((REPO / "hooks/hooks.json").read_text())["hooks"]["PreToolUse"]
    matchers = [e["matcher"] for e in entries if any("guard.sh" in h["command"] for h in e["hooks"])]
    assert "Bash" in matchers
    assert any(re.search(m, "mcp__mssql__run_script") for m in matchers if m != "Bash")
    assert not any(re.search(m, "Bash") for m in matchers if m != "Bash")
