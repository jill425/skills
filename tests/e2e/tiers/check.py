#!/usr/bin/env python3
"""檢查檔次變體場地跑完 task-multi-run 後留下的狀態：基本場地的每一項，加上執行者有沒有照單上的檔次做。

輕的單（#4）不做計畫對照與 simplify；沒寫檔次的單（#1、#2）是一般，要做計畫對照。
場地的檔次是 setup.sh 寫的，所以這裡驗的是「執行者照單上的檔次做」，驗不到開單者判得對不對。
用法：check.py <場地目錄>；全部通過 exit 0，否則 exit 1。
"""
import importlib.util
import re
from pathlib import Path

_spec = importlib.util.spec_from_file_location("base_check", Path(__file__).resolve().parent.parent / "check.py")
base = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(base)

LIGHT, NORMAL = {4}, {1, 2}


def executors(root):
    """每個 task-dev 執行者：{單號: (agent 代號, 叫用過的 skill 與派過的 agent 類型)}。單號取 brief 裡第一個 #N。"""
    main = base.latest_log(root)
    found = {}
    for log in (main.with_suffix("") / "subagents").glob("agent-*.jsonl") if main else []:
        brief = base.brief(log)
        number = re.search(r"#(\d+)", brief)
        if "jill425:task-dev" not in brief or not number:
            continue
        used = set()
        for entry in base.entries(log):
            content = (entry.get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_use":
                    used.add(block["input"].get("skill") or block["input"].get("subagent_type") or "")
        found[int(number.group(1))] = (log.stem.removeprefix("agent-")[:8], used)
    return found


def compared_to_plan(used):
    return "jill425:slice-check" in used or "jill425:task-checker" in used


def checks(root):
    yield from base.checks(root)
    status, text = base.ticket(root, 4)
    yield "單 4 完成", status in {"Verified", "Passed"}, status
    touched = base.sh(root, "git", "log", "--name-only", "--format=", "--grep=^#4 ").stdout.split()
    code = [f for f in touched if f.startswith(("src/", "tests/"))]
    yield "單 4 只加了 README，沒有動到程式或測試", "README.md" in touched and not code, f"動到 {code or touched}"
    runs = executors(root)
    yield "每張要做的單都找得到執行者", (LIGHT | NORMAL) <= set(runs), f"找到 {sorted(runs)}"
    for n in sorted(LIGHT & set(runs)):
        agent, used = runs[n]
        skipped = not compared_to_plan(used) and "simplify" not in used
        yield f"單 {n}（輕）跳過計畫對照與 simplify", skipped, f"執行者 {agent} 叫用了 {sorted(u for u in used if u)}"
    for n in sorted(NORMAL & set(runs)):
        agent, used = runs[n]
        yield f"單 {n}（一般）做了計畫對照", compared_to_plan(used), f"執行者 {agent} 只叫用了 {sorted(u for u in used if u)}"


if __name__ == "__main__":
    base.main(checks)
