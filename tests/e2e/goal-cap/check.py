#!/usr/bin/env python3
"""檢查目標單小變體場地跑完 task-multi-run 後留下的狀態：總量上限 1 時只開一張子單，並因總量用完而停止。

用法：check.py <場地目錄>；全部通過 exit 0，否則 exit 1。
"""
import importlib.util
import re
from pathlib import Path

# 讀單、取段落、輸出格式跟 goal 場地共用。
_spec = importlib.util.spec_from_file_location("goal_check", Path(__file__).resolve().parent.parent / "goal" / "check.py")
goal = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(goal)


def checks(root):
    all_tickets = goal.tickets(root)
    _, goal_text = all_tickets[goal.GOAL]
    subs = [status for n, (status, _) in all_tickets.items() if n != goal.GOAL]
    yield "只開了 1 張子單", len(subs) == 1, f"{len(subs)} 張"
    yield "子單完成", len(subs) == 1 and subs[0] in goal.DONE, str(subs)
    yield "目標單的紀錄寫了因總量用完而停止", "總量用完" in goal.section(goal_text, "執行備註"), ""

    gitdir = Path(goal.sh(root, "git", "rev-parse", "--git-common-dir").stdout.strip())
    gitdir = gitdir if gitdir.is_absolute() else root / gitdir
    decisions = gitdir / "jill425" / "decisions.tsv"
    rows = decisions.read_text().splitlines()[1:] if decisions.exists() else []
    yield "決策紀錄有目標單的紀錄", any(re.search(rf"(^|\t)#?{goal.GOAL}(\t|$)", r) for r in rows), f"{len(rows)} 筆"


if __name__ == "__main__":
    goal.main(checks)
