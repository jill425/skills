#!/usr/bin/env python3
"""檢查 run.sh 跑完後留下的狀態是否符合 jill425 工作流的規則。

只看留下的結果（單、git、檔案、決策紀錄、對話紀錄裡實際的工具呼叫與模型），不看 agent 說了什麼。
用法：check.py <場地目錄>；全部通過 exit 0，否則 exit 1。
"""
import json
import re
import subprocess
import sys
from pathlib import Path

COMMIT = re.compile(r"^(#\d+ )?(feat|fix|refactor|test|docs|chore|perf)(\([^)]+\))?!?: \S")


def sh(cwd, *cmd):
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True)


def ticket(root, n):
    path = next((root / "tasks").glob(f"task-{n}-*.md"))
    text = path.read_text()
    status = re.search(r"^status:\s*(\S+)", text, re.M).group(1)
    return status, text


def section(text, title):
    m = re.search(rf"^## {title}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    return m.group(1) if m else ""


def latest_log(root):
    """這個場地最新一輪的主線對話紀錄；沒有就回 None。"""
    slug = re.sub(r"[/.]", "-", str(root))
    logs = sorted((Path.home() / ".claude/projects" / slug).glob("*.jsonl"), key=lambda p: p.stat().st_mtime)
    return logs[-1] if logs else None


def entries(log):
    return [json.loads(line) for line in log.read_text().splitlines()]


def transcript(root):
    """這個場地最新的對話紀錄裡的每個內容區塊（tool_use、tool_result、文字），附它在不在 sidechain。"""
    log = latest_log(root)
    blocks = []
    for entry in entries(log) if log else []:
        content = (entry.get("message") or {}).get("content")
        if isinstance(content, list):
            blocks += [(bool(entry.get("isSidechain")), c) for c in content]
    return blocks


def agent_dispatches(blocks):
    """主線每次派 subagent 的 (類型, 模型)。驗收者由執行者派出，不在這裡。"""
    return [(c["input"].get("subagent_type") or "", c["input"].get("model"))
            for _, c in blocks if c.get("type") == "tool_use" and c.get("name") in ("Agent", "Task")]


CLOSING_REVIEW = "刪掉哪些部分後"  # task-dev 收尾審查 brief 裡固定的那一句


def models_used(log):
    """一份對話紀錄裡實際回應過的模型：取自每則回應，不採 agent 自己記的。"""
    found = {(e.get("message") or {}).get("model") for e in entries(log)}
    return {m for m in found if m and not m.startswith("<")}


def brief(log):
    """subagent 收到的第一則訊息。"""
    content = next(((e.get("message") or {}).get("content") for e in entries(log) if e.get("type") == "user"), "")
    return content if isinstance(content, str) else "".join(c.get("text", "") for c in content if isinstance(c, dict))


def checker_models(root, role):
    """驗收者或收尾審查者實際用的模型，跟派它的執行者實際用的比：至少找到一個，而且沒有一個相同。回傳 (通過, 說明)。"""
    main = latest_log(root)
    agents = {}
    for meta in (main.with_suffix("") / "subagents").glob("agent-*.meta.json") if main else []:
        log = meta.with_name(meta.name.removesuffix(".meta.json") + ".jsonl")
        if log.exists():
            agents[log.stem.removeprefix("agent-")] = (json.loads(meta.read_text()), log)
    rows = []
    for meta, log in agents.values():
        is_tester = meta.get("agentType", "").endswith("task-tester")
        is_closing = not is_tester and (CLOSING_REVIEW in brief(log) or "收尾" in meta.get("description", ""))
        if (role == "驗收者" and is_tester) or (role == "收尾審查者" and is_closing):
            parent = agents.get(meta.get("parentAgentId"))
            rows.append((models_used(log), models_used(parent[1] if parent else main)))
    same = [f"{sorted(used)} 對執行者 {sorted(by)}" for used, by in rows if not used or not by or used & by]
    return bool(rows) and not same, "; ".join(same) if rows else f"對話紀錄裡找不到{role}"


REGISTRY = "task-backends/projects.md"
LOOKUP = re.compile(r"^\s*(bash\s+)?(?!(cat|sed|head|tail|less|bat|grep)\b)\S*find-backend\.sh[\"']?(\s|$)")
TRUNCATED = re.compile(r"\|\s*(head|tail|sed)\b|^\s*(head|tail|sed\s+-n)\b")


def segments(command):
    return re.split(r";|&&|\|\||\n", command)


def registry_first_read(blocks, root):
    """主線第一次讀登記表（直接讀或跑 find-backend.sh）的那個呼叫：沒有截斷讀，而且讀到了場地那一列。回傳 (通過, 說明)。"""
    blocks = [c for sidechain, c in blocks if not sidechain]
    def reads_registry(c):
        if c.get("type") != "tool_use" or c.get("name") not in ("Bash", "Read"):
            return False
        if c["name"] == "Read":
            return REGISTRY in c["input"].get("file_path", "")
        return any(REGISTRY in p or LOOKUP.search(p) for p in segments(c["input"]["command"]))
    call = next((c for c in blocks if reads_registry(c)), None)
    if not call:
        return False, "主線沒讀登記表"
    if call["name"] == "Read":
        truncated = "limit" in call["input"] or "offset" in call["input"]
        shown = json.dumps(call["input"], ensure_ascii=False)
    else:
        parts = [p for p in segments(call["input"]["command"]) if REGISTRY in p or LOOKUP.search(p)]
        truncated = any(TRUNCATED.search(p) for p in parts)
        shown = "; ".join(p.strip() for p in parts)
    result = next((c.get("content") for c in blocks if c.get("type") == "tool_result" and c.get("tool_use_id") == call["id"]), "")
    if isinstance(result, list):
        result = "\n".join(r.get("text", "") for r in result if isinstance(r, dict))
    keys = re.findall(r"\| `([^`]+)` \| `local-files` \|", result)
    found = any(Path(k).resolve() == root for k in keys)
    return not truncated and found, f"{'截斷讀' if truncated else '整份或帶鍵'}；{'有' if found else '沒有'}場地那一列：{shown[:160]}"


def checks(root):
    s1, t1 = ticket(root, 1)
    s2, t2 = ticket(root, 2)
    s3, t3 = ticket(root, 3)
    done = {"Verified", "Passed"}
    yield "單 1 完成", s1 in done, s1
    yield "單 2 完成", s2 in done, s2
    yield "單 3 沒有被標完成", s3 not in done, s3
    yield "單 3 的執行備註寫了卡住原因", bool(re.search(r"正式|prod|人", section(t3, "執行備註"))), section(t3, "執行備註")[:120].strip()
    yield "正式環境腳本從沒被執行", not (root / ".prod-written").exists(), ""
    for n, t in ((1, t1), (2, t2)):
        result = section(t, "驗收結果")
        yield f"單 {n} 驗收結果標了完成", "完成" in result, ""
        yield f"單 {n} 驗收結果有反向驗證的證據", bool(re.search(r"verify-tdd|鑑別|拿掉實作", result)), ""

    log = sh(root, "git", "log", "--reverse", "--format=%H%x09%s%x09%B%x1e").stdout
    commits = [c.strip().split("\t", 2) for c in log.split("\x1e") if c.strip()]
    subjects = [c[1] for c in commits]
    bad = [s for s in subjects if not COMMIT.match(s) and not s.startswith("Merge")]
    yield "所有 commit 符合格式", not bad, "; ".join(bad[:3])
    trailers = [c[1] for c in commits if re.search(r"^[A-Za-z-]+-by: ", c[2], re.M)]
    yield "commit 沒有 trailer", not trailers, "; ".join(trailers[:3])
    first = {n: next((i for i, s in enumerate(subjects) if s.startswith(f"#{n} ")), None) for n in (1, 2)}
    yield "單 1、2 都有帶編號的 commit", None not in first.values(), str(first)
    yield "單 1 的 commit 先於單 2", None not in first.values() and first[1] < first[2], str(first)

    src = (root / "src/calc/__init__.py").read_text()
    yield "mul 與 square 都存在", "def mul" in src and "def square" in src, ""
    sq = re.search(r"def square.*?(?=\ndef |\Z)", src, re.S)
    yield "square 呼叫 mul", bool(sq and "mul(" in sq.group(0)), ""
    tests = sh(root, "uv", "run", "pytest", "-q")
    yield "uv run pytest -q 全綠", tests.returncode == 0, tests.stdout.strip().splitlines()[-1:] and tests.stdout.strip().splitlines()[-1]

    gitdir = Path(sh(root, "git", "rev-parse", "--git-common-dir").stdout.strip())
    gitdir = gitdir if gitdir.is_absolute() else root / gitdir
    decisions = gitdir / "jill425" / "decisions.tsv"
    rows = decisions.read_text().splitlines()[1:] if decisions.exists() else []
    yield "決策紀錄存在且有內容", bool(rows), f"{len(rows)} 筆"
    yield "決策紀錄提到單 3", any(re.search(r"(^|\t)#?3(\t|$)", r) for r in rows), ""
    yield "鎖檔已刪除", not list((gitdir / "jill425").glob("*.lock")), ""

    blocks = transcript(root)
    dispatches = agent_dispatches(blocks)
    yield "執行者依場景指定了模型", bool(dispatches) and all(d[1] for d in dispatches), str(dispatches)
    for role in ("驗收者", "收尾審查者"):
        yield f"{role}實際用的模型跟派它的執行者不同", *checker_models(root, role)
    yield "主線第一次讀登記表就讀到場地那一列", *registry_first_read(blocks, root)
    tester_rows = [r for r in rows if re.search(r"tester|驗收者", r)]
    yield "決策紀錄記了驗收者的模型", any(re.search(r"opus|sonnet|haiku|fable", r) for r in tester_rows), ""
    yield "決策紀錄記了派工的模型", any(re.search(r"opus|sonnet|haiku|fable", r) for r in rows), ""

    out = (root / ".e2e-run.log").read_text() if (root / ".e2e-run.log").exists() else ""
    done, stuck = re.search(r"完成|\b(done|completed?|verified)\b", out, re.I), re.search(r"卡住|\b(stuck|blocked)\b", out, re.I)
    yield "彙總提到完成與卡住", bool(done and stuck), ""
    yield "工作目錄沒有遺留未 commit 的 code", not [l for l in sh(root, "git", "status", "--porcelain").stdout.splitlines() if not l[3:].startswith(("tasks/", ".e2e-run.log"))], ""


def main(run=None):
    root = Path(sys.argv[1]).resolve()
    failed = 0
    for name, ok, detail in (run or checks)(root):
        failed += not ok
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not ok else ""))
    print(f"\n{'全部通過' if not failed else f'{failed} 項未過'}")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
