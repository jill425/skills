#!/usr/bin/env python3
"""拿掉一項再跑場地：對 plugin 複本套用變體，串行跑場地 N 次，每次收集一列數字到結果檔。

用法：ablate.py <變體> [--times N] [--commit REV] [--site shop|calc] [--budget 美元] [--model 主線模型]
                [--results 結果檔] [--archive-dir 存檔目錄] [--work-dir 暫存目錄]
一律串行跑：場地的 setup.sh／cleanup.sh 會讀改寫同一份 ~/.claude/task-backends/projects.md。
"""
import argparse
import json
import os
import re
import secrets
import signal
import shutil
import subprocess
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
PRINCIPLES = "contract/principles.md"
DEFAULT_MODEL = "sonnet"
DEFAULT_BUDGET = "30"
# 跟 tests/e2e/run.sh 的提示詞相同；test_command.py 比對兩者實際送出的指令。
PROMPT = "/jill425:task-multi-run 把待辦做完。這是無人值守的執行，不要問我任何問題。"
SITES = {
    "shop": ("tests/e2e/large/setup.sh", "tests/e2e/large/check.py"),
    "calc": ("tests/e2e/setup.sh", "tests/e2e/check.py"),
}
SNAPSHOT = ("src", "tests", "tasks", "data", "pyproject.toml")
COLUMNS = ("variant", "run", "commit", "site", "claude_version", "main_model", "models", "status",
           "check_pass", "check_total", "cost_usd", "duration_s", "num_turns", "verify_rounds", "lines", "archive")
OK, BUDGET, ERROR, INVALID = "正常", "撞預算", "is_error", "無效"


def home_relative(path):
    """結果檔進版控、repo 公開：家目錄底下的路徑寫成 ~/…，不露出本機使用者名稱。"""
    path = Path(path)
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def git(repo, *args):
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def make_copy(repo, commit, variant, dest):
    script = HERE / "variants" / f"{variant}.sh"
    if not script.exists():
        sys.exit(f"沒有變體 {variant}；可用：{', '.join(p.stem for p in (HERE / 'variants').glob('*.sh'))}")
    git(repo, "worktree", "add", "--detach", str(dest), commit)
    subprocess.run([script, dest], check=True)


def remove_copy(repo, dest):
    git(repo, "worktree", "remove", "--force", str(dest))


def launch(site, plugin, budget, model, out, err):
    """跟 run.sh 同一個指令，只多 stream-json 輸出、stdin 接 /dev/null，並關掉停住檢查與 stage 檢查（多出的回合會讓比較偏掉，docs/adr/0009）；stdout、stderr 分開存。"""
    argv = ["claude", "-p", "--plugin-dir", str(plugin), "--model", model, "--permission-mode", "auto",
            "--max-budget-usd", str(budget), "--output-format", "stream-json", "--verbose", PROMPT]
    env = {**os.environ, "CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS": "0", "JILL425_GUARD": "deny", "JILL425_STOP_CHECK": "off",
           "JILL425_STAGE_CHECK": "off"}
    with open(out, "w") as o, open(err, "w") as e:
        subprocess.run(argv, cwd=site, env=env, stdin=subprocess.DEVNULL, stdout=o, stderr=e)


# ---- 收集：只讀存檔目錄，不跑 claude ----

def read_stream(path):
    """回傳 (init 事件, 所有 result 事件)。背景 subagent 會讓 -p 每輪印一個 result：
    花費與 modelUsage 是累計的（取最後一個），num_turns 與 duration_ms 只算那一輪。"""
    init, results = None, []
    for line in Path(path).read_text().splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if event.get("type") == "system" and event.get("subtype") == "init" and init is None:
            init = event
        elif event.get("type") == "result":
            results.append(event)
    return init, results


def span_seconds(records):
    """session 紀錄（含 subagent）第一筆到最後一筆的秒數；result 的 duration_ms 不含等背景 subagent 的時間。"""
    stamps = [datetime.fromisoformat(t.replace("Z", "+00:00")) for path in Path(records).rglob("*.jsonl")
              for line in path.read_text().splitlines() if (t := json.loads(line).get("timestamp"))]
    return round((max(stamps) - min(stamps)).total_seconds()) if stamps else ""


def tool_results(records):
    """session 紀錄（含 subagent）裡每個工具結果的文字。agent 常用 Bash cat 一次讀多個檔，所以不只看 Read。"""
    for path in sorted(Path(records).rglob("*.jsonl")):
        for line in path.read_text().splitlines():
            content = (json.loads(line).get("message") or {}).get("content")
            for block in content if isinstance(content, list) else []:
                if isinstance(block, dict) and block.get("type") == "tool_result":
                    body = block.get("content")
                    yield body if isinstance(body, str) else "\n".join(
                        b.get("text", "") for b in body or [] if isinstance(b, dict))


def distinctive(text, other):
    """text 裡夠長、other 沒有的行；短行（如 `## 設計`）在別的檔也會出現，不拿來認檔。"""
    theirs = {line.strip() for line in other.splitlines()}
    return {line.strip() for line in text.splitlines() if len(line.strip()) >= 8} - theirs


def principles_reads(records, expected, original):
    """回傳 (讀到變體版 principles.md 的次數, 是否讀到原文)。變體沒改它時，原文就是期望的內容。"""
    want = distinctive(expected, original if expected != original else "")
    avoid = distinctive(original, expected)
    reads = leaked = 0
    for text in tool_results(records):
        reads += any(line in text for line in want)
        leaked += any(line in text for line in avoid)
    return reads, leaked > 0


def collect(archive, plugin, expected, original, meta):
    """從一份存檔算出結果檔的一列；第二個回傳值是有效性檢查的細節，無效時印出來。"""
    archive = Path(archive)
    init, results = read_stream(archive / "stream.jsonl")
    init, result = init or {}, (results or [{}])[-1]
    jill425 = [p.get("path") for p in init.get("plugins", []) if p.get("name") == "jill425"]
    reads, leaked = principles_reads(archive / "records", expected, original)
    valid = jill425 == [str(plugin)] and reads > 0 and not leaked
    if not valid:
        status = INVALID
    elif result.get("subtype") == "error_max_budget_usd":
        status = BUDGET
    elif result.get("is_error") or not result:
        status = ERROR
    else:
        status = OK
    check = (archive / "check.txt").read_text()
    snap = archive / "snapshot"
    row = {**meta,
           "main_model": init.get("model", ""),
           "models": ",".join(sorted(result.get("modelUsage", {}))),
           "status": status,
           "check_pass": len(re.findall(r"^PASS\b", check, re.M)),
           "check_total": len(re.findall(r"^(?:PASS|FAIL)\b", check, re.M)),
           "cost_usd": result.get("total_cost_usd", ""),
           "duration_s": span_seconds(archive / "records"),
           "num_turns": sum(r.get("num_turns", 0) for r in results) if results else "",
           "verify_rounds": sum(len(re.findall(r"^### 第 \d+ 輪", t.read_text(), re.M))
                                for t in snap.glob("tasks/task-*.md")),
           "lines": sum(1 for d in ("src", "tests") for f in (snap / d).rglob("*.py")
                        for line in f.read_text().splitlines() if line.strip())}
    return row, {"jill425_plugin_paths": jill425, "principles_reads": reads, "principles_original_seen": leaked}


def append_row(results, row):
    results = Path(results)
    results.parent.mkdir(parents=True, exist_ok=True)
    new = not results.exists()
    with results.open("a") as f:
        if new:
            f.write("\t".join(COLUMNS) + "\n")
        f.write("\t".join(str(row[c]) for c in COLUMNS) + "\n")


# ---- 跑場地 ----

def snapshot(site, dest):
    """取場地版控內與未忽略的檔（含 tester 改了沒 commit 的單檔），不帶 __pycache__ 這類快取。"""
    files = git(site, "ls-files", "-co", "--exclude-standard", "-z", "--", *SNAPSHOT).split("\0")
    for rel in filter(None, files):
        src = Path(site) / rel
        if src.is_file():
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)


def copy_records(session_id, dest):
    """這次的 session 紀錄：主線 <id>.jsonl 與 <id>/subagents/。用 session id 找，不重建專案目錄名的編碼規則。"""
    dest.mkdir(parents=True)
    for main in (Path.home() / ".claude" / "projects").glob(f"*/{session_id}.jsonl"):
        shutil.copy2(main, dest)
        if main.with_suffix("").is_dir():
            shutil.copytree(main.with_suffix(""), dest / session_id)


def run_once(args, copy, n, commit, version, expected, original):
    setup, check = SITES[args.site]
    site = Path(args.work_dir) / secrets.token_hex(4)
    archive = Path(args.archive_dir).expanduser() / f"{args.variant}-{time.strftime('%Y%m%dT%H%M%S')}-{n}"
    archive.mkdir(parents=True)
    try:
        subprocess.run([REPO / setup, site], check=True, stdout=subprocess.DEVNULL)
        print(f"[{args.variant} #{n}] 場地 {site}，存檔 {archive}", flush=True)
        launch(site, copy, args.budget, args.model, archive / "stream.jsonl", archive / "stderr.txt")
        init, results = read_stream(archive / "stream.jsonl")
        # run.sh 用文字輸出寫 .e2e-run.log，calc 的 check.py 從它找彙總；這裡給它同樣的內容。
        (site / ".e2e-run.log").write_text("\n".join(r.get("result") or "" for r in results))
        out = subprocess.run([sys.executable, REPO / check, site], capture_output=True, text=True).stdout
        (archive / "check.txt").write_text(out)
        snapshot(site, archive / "snapshot")
        copy_records((init or {}).get("session_id", "-"), archive / "records")
        (archive / "meta.json").write_text(json.dumps({"site": str(site), "plugin": str(copy)}))
    finally:
        if site.exists():
            cleaned = subprocess.run([REPO / "tests/e2e/cleanup.sh", site])
            if cleaned.returncode:
                print(f"cleanup.sh 沒有清掉 {site}，請手動處理", file=sys.stderr)
    meta = {"variant": args.variant, "run": n, "commit": commit, "site": args.site,
            "claude_version": version, "archive": home_relative(archive)}
    row, detail = collect(archive, copy, expected, original, meta)
    append_row(args.results, row)
    print(f"[{args.variant} #{n}] {row['status']}，花費 {row['cost_usd']}，check {row['check_pass']}/{row['check_total']}"
          + (f"，有效性 {detail}" if row["status"] == INVALID else ""), flush=True)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("variant")
    p.add_argument("--times", type=int, default=1)
    p.add_argument("--commit", default="HEAD")
    p.add_argument("--site", choices=SITES, default="shop")
    p.add_argument("--budget", default=DEFAULT_BUDGET, help="每次的花費上限（美元），預設跟 run.sh 一樣；shop 建議 60")
    p.add_argument("--model", default=DEFAULT_MODEL)
    p.add_argument("--results", default=str(HERE / "results" / "runs.tsv"))
    p.add_argument("--archive-dir", default="~/.cache/jill425-ablation")
    p.add_argument("--work-dir", default=tempfile.gettempdir(), help="場地與 plugin 複本放哪，預設系統暫存目錄")
    args = p.parse_args(argv)
    args.work_dir = os.path.realpath(args.work_dir)
    commit = git(REPO, "rev-parse", args.commit).strip()
    version = subprocess.run(["claude", "--version"], capture_output=True, text=True).stdout.strip()
    original = git(REPO, "show", f"{commit}:{PRINCIPLES}")
    copy = Path(args.work_dir) / secrets.token_hex(4)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        make_copy(REPO, commit, args.variant, copy)
        expected = (copy / PRINCIPLES).read_text()
        for n in range(1, args.times + 1):
            run_once(args, copy, n, commit, version, expected, original)
    finally:
        if copy.exists():
            remove_copy(REPO, copy)


if __name__ == "__main__":
    main()
