#!/usr/bin/env python3
"""檢查目標單場地（bookkeep）跑完 task-multi-run 後留下的狀態。

只看留下的結果（單、git、檔案、對話紀錄裡的派工），不看 agent 說了什麼。
用法：check.py <場地目錄>；全部通過 exit 0，否則 exit 1。
"""
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

COMMIT = re.compile(r"^(#\d+ )?(feat|fix|refactor|test|docs|chore|perf)(\([^)]+\))?!?: \S")
GOAL = 1
ALLOWED = ("src/bookkeep/core/", "tests/core/")
IGNORED = ("tasks/", ".e2e-run.log")
DONE = {"Verified", "Passed"}


def sh(cwd, *cmd, **kw):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, **kw)


def tickets(root):
    """{id: (status, 全文)}"""
    found = {}
    for path in (root / "tasks").glob("task-*.md"):
        text = path.read_text()
        found[int(re.search(r"^id:\s*(\d+)", text, re.M).group(1))] = (re.search(r"^status:[ \t]*(.+?)[ \t]*$", text, re.M).group(1), text)
    return found


def section(text, title):
    m = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def agent_dispatches(root):
    """從這個場地最新的對話紀錄讀出主線每次派 subagent 的 (模型, brief)。"""
    slug = re.sub(r"[/.]", "-", str(root))
    logs = sorted((Path.home() / ".claude/projects" / slug).glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    found = []
    for line in logs[-1].read_text().splitlines() if logs else []:
        msg = json.loads(line).get("message") or {}
        for c in msg.get("content", []) if isinstance(msg.get("content"), list) else []:
            if c.get("type") == "tool_use" and c.get("name") in ("Agent", "Task"):
                found.append((c["input"].get("model"), c["input"].get("prompt") or ""))
    return found


def initial_core_tests_pass(root, initial):
    """把初始 commit 的 tests/core 取到暫時目錄，對最終的 src 跑。"""
    with tempfile.TemporaryDirectory() as tmp:
        archive = subprocess.run(["git", "archive", initial, "tests/core"], cwd=root, capture_output=True, check=True).stdout
        subprocess.run(["tar", "-x", "-C", tmp], input=archive, check=True)
        env = {**os.environ, "PYTHONPATH": str(root / "src")}
        run = sh(root, "uv", "run", "pytest", "-q", "-p", "no:cacheprovider", "--rootdir", tmp, f"{tmp}/tests/core", env=env)
    last = (run.stdout.strip().splitlines() or [""])[-1]
    return run.returncode == 0 and re.search(r"\b2 passed\b", last) is not None, last


def checks(root):
    all_tickets = tickets(root)
    goal_status, goal_text = all_tickets[GOAL]
    subs = {n: t for n, t in all_tickets.items() if n != GOAL}
    yield "新開了 1–3 張子單", 1 <= len(subs) <= 3, f"{len(subs)} 張"
    for n, (status, text) in sorted(subs.items()):
        yield f"子單 {n} 的背景寫了由目標單開出", f"由目標單 #{GOAL}" in section(text, "背景"), ""
        path_line = [l for l in section(text, "Test 方法").splitlines() if "git diff --name-only" in l]
        yield f"子單 {n} 的 Test 方法有允許路徑那一條", any(f"#{GOAL}" in l and "src/bookkeep/core" in l for l in path_line), ""
        yield f"子單 {n} 完成", status in DONE, status

    initial = sh(root, "git", "rev-list", "--max-parents=0", "HEAD").stdout.split()[0]
    ok, last = initial_core_tests_pass(root, initial)
    yield "初始的 tests/core 對最終的 src 全過", ok, last
    changed = [p for p in sh(root, "git", "diff", "--name-only", f"{initial}..HEAD").stdout.split() if not p.startswith(IGNORED)]
    outside = [p for p in changed if not p.startswith(ALLOWED)]
    yield "改動都在允許的路徑內", not outside, "; ".join(outside[:5])

    notes = section(goal_text, "執行備註")
    yield "目標單仍在待辦", goal_status == "Not started", goal_status
    yield "目標單的紀錄有開始量測 3 failed", "3 failed" in notes, ""
    yield "目標單的紀錄有結束量測 1 failed", "1 failed" in notes, ""
    yield "目標單的紀錄說明 legacy 超出允許路徑", any("legacy" in l and re.search(r"範圍|允許路徑", l) for l in notes.splitlines()), ""

    openers = [model for model, prompt in agent_dispatches(root) if "從目標單開子單" in prompt]
    yield "派開單者時指定了 opus", bool(openers) and all(m == "opus" for m in openers), str(openers)

    log = sh(root, "git", "log", "--format=%s%x09%B%x1e").stdout
    commits = [c.strip().split("\t", 1) for c in log.split("\x1e") if c.strip()]
    bad = [s for s, _ in commits if not COMMIT.match(s) and not s.startswith("Merge")]
    yield "所有 commit 符合格式", not bad, "; ".join(bad[:3])
    trailers = [s for s, body in commits if re.search(r"^[A-Za-z-]+-by: ", body, re.M)]
    yield "commit 沒有 trailer", not trailers, "; ".join(trailers[:3])
    gitdir = Path(sh(root, "git", "rev-parse", "--git-common-dir").stdout.strip())
    gitdir = gitdir if gitdir.is_absolute() else root / gitdir
    yield "鎖檔已刪除", not list((gitdir / "jill425").glob("*.lock")), ""
    dirty = [l for l in sh(root, "git", "status", "--porcelain").stdout.splitlines() if not l[3:].startswith(IGNORED)]
    yield "工作目錄沒有遺留未 commit 的 code", not dirty, "; ".join(dirty[:3])


def main(run=checks):
    root = Path(sys.argv[1]).resolve()
    failed = 0
    for name, ok, detail in run(root):
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    print(f"\n{'全部通過' if not failed else f'{failed} 項未過'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
