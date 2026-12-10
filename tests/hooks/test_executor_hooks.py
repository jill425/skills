"""hooks/agent-name-check.sh 與 hooks/executor-stop-check.sh 的回歸案例。

對話紀錄是合成的，欄位結構照真實 subagent 紀錄（`~/.claude/projects/*/*/subagents/agent-*.jsonl`）：
一行一個 JSON，`type` 是 user／assistant，內容在 `message.content`（字串，或 text／tool_use／tool_result 區塊的陣列）。
macOS 內建的 bash 3.2 與 PATH 上的 bash 都跑一次。
"""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
NAME_CHECK = REPO / "hooks/agent-name-check.sh"
STOP_CHECK = REPO / "hooks/executor-stop-check.sh"
SHELLS = sorted({p for p in ("/bin/bash", shutil.which("bash")) if p and Path(p).exists()})

EXECUTOR_BRIEF = "使用者的原始目標：把 #3 做完。做法：叫用 `jill425:task-dev` 做這張單；叫不到就讀 skills/task-dev/SKILL.md 照做。"
OPENER_BRIEF = "目標單 #9。做法：照 `/x/skills/task-plan/SKILL.md`〈從目標單開子單〉做，這次最多開 2 張。"
WAITING = "Waiting for the full test run."
HANDED_BACK = "單號：#3\n結果：完成\n分支與 commits：main"


def clean_env(tmp_path, **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("JILL425_")}
    env["TMPDIR"] = str(tmp_path / "tmp")
    (tmp_path / "tmp").mkdir(exist_ok=True)
    env.update(extra)
    return env


def run(shell, script, payload, env):
    raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    done = subprocess.run([shell, script], input=raw, env=env, capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert done.stderr == ""
    return json.loads(done.stdout) if done.stdout.strip() else None


# ---------- agent-name-check ----------

@pytest.fixture(params=SHELLS)
def name_check(request, tmp_path):
    def check(tool_input, tool="Agent", **env):
        out = run(request.param, NAME_CHECK, {"hook_event_name": "PreToolUse", "tool_name": tool, "tool_input": tool_input},
                  clean_env(tmp_path, **env))
        if out is None:
            return "pass", ""
        spec = out["hookSpecificOutput"]
        assert spec["hookEventName"] == "PreToolUse"
        return spec["permissionDecision"], spec["permissionDecisionReason"]
    return check


@pytest.mark.parametrize("tool,tool_input", [
    ("Agent", {"name": "exec-3", "subagent_type": "general-purpose", "prompt": EXECUTOR_BRIEF}),
    ("Task", {"name": "exec-3", "subagent_type": "general-purpose", "prompt": EXECUTOR_BRIEF}),
    ("Agent", {"name": "opener", "prompt": OPENER_BRIEF}),
])
def test_name_check_denies_named_executor_and_opener(name_check, tool, tool_input):
    decision, reason = name_check(tool_input, tool=tool)
    assert decision == "deny"
    assert reason.startswith("jill425：派執行者不帶 name")
    assert "JILL425_NAME_CHECK=off" in reason


@pytest.mark.parametrize("tool_input", [
    {"prompt": EXECUTOR_BRIEF},
    {"name": "", "prompt": EXECUTOR_BRIEF},
    {"name": None, "prompt": EXECUTOR_BRIEF},
    {"name": "helper", "prompt": "Summarize the README."},
    {"name": "reader", "prompt": "讀 skills/task-plan/SKILL.md，摘要它的步驟。"},
    {"name": "reader", "prompt": "比對 skills/task-dev/SKILL.md 與 README 的說法。"},
])
def test_name_check_passes_other_calls(name_check, tool_input):
    assert name_check(tool_input)[0] == "pass"


def test_name_check_can_be_turned_off(name_check):
    assert name_check({"name": "exec-3", "prompt": EXECUTOR_BRIEF}, JILL425_NAME_CHECK="off")[0] == "pass"


@pytest.mark.parametrize("shell", SHELLS)
def test_name_check_passes_broken_input(shell, tmp_path):
    assert run(shell, NAME_CHECK, "not json", clean_env(tmp_path)) is None


# ---------- executor-stop-check ----------

def user(content):
    return {"type": "user", "message": {"role": "user", "content": content}}


def text(t):
    return {"type": "assistant", "message": {"role": "assistant", "content": [{"type": "text", "text": t}]}}


def tool_use(name, tool_input):
    return {"type": "assistant", "message": {"role": "assistant", "content": [
        {"type": "tool_use", "id": "toolu_01", "name": name, "input": tool_input}]}}


def tool_result(content="ok"):
    return user([{"tool_use_id": "toolu_01", "type": "tool_result", "content": content}])


SKILL_CALL = tool_use("Skill", {"skill": "jill425:task-dev", "args": "3"})
READ_SKILL_FILE = tool_use("Read", {"file_path": "/home/u/.claude/plugins/cache/jill425/jill425/0.2.2/skills/task-dev/SKILL.md"})
NOTIFICATION = user("[SYSTEM NOTIFICATION - NOT USER INPUT]\nThis is an automated background-task event.\n<task-notification>…</task-notification>")
HOOK_FEEDBACK = user("Stop hook feedback:\nother-plugin: run the linter before stopping.")
NEW_MESSAGE = user('Another Claude session sent a message:\n<agent-message from="main">\n回答：用方案 A。\n</agent-message>')


def executor(*tail, brief=EXECUTOR_BRIEF, entry=SKILL_CALL):
    return [user(brief), entry, tool_result(), *tail]


@pytest.fixture(params=SHELLS)
def stop_check(request, tmp_path):
    counter = iter(range(1000))

    def check(rows, *, agent_id="a1", last=None, via="agent_transcript_path", handback=None, **env):
        path = tmp_path / f"t{next(counter)}" / "session" / "subagents" / f"agent-{agent_id}.jsonl"
        path.parent.mkdir(parents=True)
        path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        payload = {"hook_event_name": "SubagentStop", "agent_id": agent_id, "stop_hook_active": False}
        if handback is not None:
            payload = {"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback", "tool_input": {"message": handback},
                       "agent_id": agent_id}
            via = "transcript_path"
        if via == "agent_transcript_path":
            payload["agent_transcript_path"] = str(path)
        else:
            payload["transcript_path"] = str(path.parent.parent) + ".jsonl"
        if last is not None:
            payload["last_assistant_message"] = last
        out = run(request.param, STOP_CHECK, payload, clean_env(tmp_path, **env))
        if out is None:
            return "pass"
        if handback is not None:
            spec = out["hookSpecificOutput"]
            assert spec["hookEventName"] == "PreToolUse" and spec["permissionDecision"] == "deny"
            assert spec["permissionDecisionReason"].startswith("jill425：你是 task-dev 的執行者")
            return "block"
        assert out["decision"] == "block"
        assert out["reason"].startswith("jill425：你是 task-dev 的執行者")
        return "block"
    return check


@pytest.mark.parametrize("rows", [
    executor(text(WAITING)),
    executor(text(WAITING), entry=READ_SKILL_FILE),
    executor(tool_use("SubagentHandback", {"message": "單號：#3\n結果：等待決定\n要決定：用哪個方案"}), tool_result(),
             NEW_MESSAGE, text(WAITING)),
    executor(tool_use("SubagentHandback", {"message": HANDED_BACK}), tool_result(), NEW_MESSAGE, text(WAITING)),
], ids=["skill-call", "read-skill-file", "old-handback-then-new-message", "done-handback-then-new-message"])
def test_stop_check_blocks_executor_that_stops_without_handing_back(stop_check, rows):
    assert stop_check(rows) == "block"


@pytest.mark.parametrize("rows,last", [
    (executor(text(HANDED_BACK)), None),
    (executor(text("x")), "單號：#3\n結果：等待決定\n等待決定：用 A 或 B？建議 A"),
    (executor(text("單號：#3\n結果：**完成**")), None),
    (executor(tool_use("SubagentHandback", {"message": HANDED_BACK}), tool_result(), text("Verify, then commit.")), None),
    (executor(tool_use("SubagentHandback", {"message": HANDED_BACK}), tool_result(), NOTIFICATION, text("That was the timer; my report is already in.")), None),
    (executor(tool_use("SubagentHandback", {"message": HANDED_BACK}), tool_result(), HOOK_FEEDBACK, text("Linter is clean.")), None),
    (executor(text(WAITING), brief="審視這一輪的紀錄。", entry=READ_SKILL_FILE), None),
    ([user("Summarize the README."), text(WAITING)], None),
], ids=["handed-back", "last-message-field", "bold-result", "handback-after-transition-text", "notification-after-handback", "hook-feedback-after-handback",
        "reviewer-read-skill-file", "not-an-executor"])
def test_stop_check_passes(stop_check, rows, last):
    assert stop_check(rows, last=last) == "pass"


@pytest.mark.parametrize("message", [WAITING, "單號：無\n結果：等待決定\nWaiting for the background sleep."],
                         ids=["no-result", "waiting-for-decision-without-question"])
def test_handback_check_denies_executor_report_without_result(stop_check, message):
    rows = executor(tool_use("Bash", {"command": "pytest", "run_in_background": True}), tool_result())
    assert stop_check(rows, handback=message) == "block"


@pytest.mark.parametrize("rows,message", [
    (executor(), HANDED_BACK),
    (executor(), "單號：#3\n結果：等待決定\n等待決定：用 A 或 B？建議 A"),
    (executor(), "**單號**：#3\n**結果**：完成"),
    (executor(), "- 單號：#3\n- 結果：等待決定\n- 等待決定：另一個 session 持有鎖，要等它還是換人做？"),
    ([user("Summarize the README."), text("ok")], WAITING),
    (executor(text(WAITING), brief="審視這一輪的紀錄。", entry=READ_SKILL_FILE), WAITING),
], ids=["handed-back", "waiting-for-decision", "bold-labels", "list-items", "not-an-executor", "reviewer-read-skill-file"])
def test_handback_check_passes(stop_check, rows, message):
    assert stop_check(rows, handback=message) == "pass"


@pytest.mark.parametrize("shell", SHELLS)
def test_block_reason_names_the_line_a_waiting_report_needs(shell, tmp_path):
    path = tmp_path / "session" / "subagents" / "agent-a1.jsonl"
    path.parent.mkdir(parents=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in executor()))
    payload = {"hook_event_name": "PreToolUse", "tool_name": "SubagentHandback", "agent_id": "a1",
               "tool_input": {"message": "單號：#3\n結果：等待決定\n原因：另一個 session 正在做這張單"},
               "agent_transcript_path": str(path)}
    out = run(shell, STOP_CHECK, payload, clean_env(tmp_path))
    assert "「等待決定：」" in out["hookSpecificOutput"]["permissionDecisionReason"]


def test_handback_and_stop_share_the_block_count(stop_check):
    rows = executor(text(WAITING))
    assert [stop_check(rows, handback=WAITING), stop_check(rows), stop_check(rows, handback=WAITING), stop_check(rows)] == \
        ["block", "block", "block", "pass"]


@pytest.mark.parametrize("shell", SHELLS)
def test_stop_check_ignores_other_tools(shell, tmp_path):
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"}, "agent_id": "a1"}
    assert run(shell, STOP_CHECK, payload, clean_env(tmp_path)) is None


def test_stop_check_finds_transcript_from_agent_id(stop_check):
    assert stop_check(executor(text(WAITING)), via="transcript_path") == "block"


def test_stop_check_lets_go_after_three_blocks_then_starts_over(stop_check):
    rows = executor(text(WAITING))
    assert [stop_check(rows) for _ in range(5)] == ["block", "block", "block", "pass", "block"]


def test_stop_check_starts_over_when_the_last_block_is_old(stop_check, tmp_path):
    rows = executor(text(WAITING))
    assert [stop_check(rows) for _ in range(3)] == ["block"] * 3
    old = time.time() - 600
    for f in (tmp_path / "tmp" / "jill425-stop-check").iterdir():
        os.utime(f, (old, old))
    assert [stop_check(rows) for _ in range(4)] == ["block", "block", "block", "pass"]


def test_stop_check_resets_after_hand_back(stop_check):
    waiting, done = executor(text(WAITING)), executor(text(HANDED_BACK))
    assert [stop_check(waiting), stop_check(waiting), stop_check(done)] == ["block", "block", "pass"]
    assert [stop_check(waiting) for _ in range(4)] == ["block", "block", "block", "pass"]


def test_stop_check_counts_each_agent_and_tmpdir_separately(stop_check, tmp_path):
    rows = executor(text(WAITING))
    for _ in range(3):
        stop_check(rows, agent_id="a1")
    assert stop_check(rows, agent_id="a2") == "block"
    assert stop_check(rows, agent_id="a1", TMPDIR=str(tmp_path)) == "block"


def test_stop_check_can_be_turned_off(stop_check):
    assert stop_check(executor(text(WAITING)), JILL425_STOP_CHECK="off") == "pass"


@pytest.mark.parametrize("shell", SHELLS)
@pytest.mark.parametrize("payload", ["not json", {"agent_id": "a1"}, {"agent_transcript_path": "/nonexistent/agent-a1.jsonl"}])
def test_stop_check_passes_broken_input(shell, tmp_path, payload):
    assert run(shell, STOP_CHECK, payload, clean_env(tmp_path)) is None


@pytest.mark.parametrize("shell", SHELLS)
def test_stop_check_skips_unparsable_lines(shell, tmp_path):
    path = tmp_path / "agent-a1.jsonl"
    path.write_text("{broken\n" + "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in executor(text(WAITING))))
    out = run(shell, STOP_CHECK, {"agent_id": "a1", "agent_transcript_path": str(path)}, clean_env(tmp_path))
    assert out["decision"] == "block"


def test_hooks_json_routes_agent_calls_and_subagent_stops():
    hooks = json.loads((REPO / "hooks/hooks.json").read_text())["hooks"]
    pre = [e["matcher"] for e in hooks["PreToolUse"] if any("agent-name-check.sh" in h["command"] for h in e["hooks"])]
    assert pre == ["Agent|Task"]
    stop = [h["command"] for e in hooks["SubagentStop"] for h in e["hooks"]]
    assert stop == ['"${CLAUDE_PLUGIN_ROOT}/hooks/executor-stop-check.sh"']
    handback = [e["matcher"] for e in hooks["PreToolUse"] if any("executor-stop-check.sh" in h["command"] for h in e["hooks"])]
    assert handback == ["SubagentHandback"]
