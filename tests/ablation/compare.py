#!/usr/bin/env python3
"""盲測比較兩個變體的存檔，並印出對照表。

用法：compare.py <結果檔> --variant <變體> [--seed N] [--table-only]
結果檔裡 baseline 與 <變體> 狀態為正常的列依序配對（要同一個 commit 與場地）；每對用中立標準與 principles 標準各審一次，每次兩種順序。
審查紀錄追加在結果檔旁（<結果檔>.reviews.jsonl）；每次執行都重審全部配對，只看表用 --table-only。
"""
import argparse
import csv
import json
import random
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from pathlib import Path

from ablate import HERE, OK, PRINCIPLES, REPO, SNAPSHOT, git

SIDE_FILES = tuple(n for n in SNAPSHOT if n != "tasks")  # 單另外處理，只留原始四段
CACHES = {"__pycache__", ".pytest_cache", ".venv", ".git"}
TICKET_SECTIONS = ("背景", "目標", "做法", "Test 方法")
NEUTRAL = """# 評分標準

逐項比較 P 與 Q，每一項是一個面向：

1. 需求：`tasks/` 每張單的目標與 Test 方法裡的每項需求有沒有做到。
2. 可讀性：第一次看的人多快能看懂每個模組做什麼、資料從哪來。
3. 測試：測試驗的是使用者看得到的結果（回傳值、錯誤、狀態），還是內部怎麼做；把行為改壞時測試會不會紅。
4. 擴充：假設要加一個同類的新需求（例如多一種規則或狀態），各要改幾處、改哪些檔。
"""
LABELS = {"neutral": "中立標準", "principles": "principles 標準"}
PROMPT = ("你是程式碼審查者。工作目錄有 P/ 與 Q/ 兩份產出，依同一組需求（各自 tasks/ 底下的單）開發；"
          "評分標準在 criteria.md。只讀這個目錄裡的檔。依標準的每個面向比較 P 與 Q，判 P、Q 或 tie，"
          "每個判定附 `檔案:行` 證據；再給整體偏好。最後：兩份產出的開發條件有一項不同，"
          "若你自認看得出哪一份是條件改過的那份，guess 填 P 或 Q，看不出填 unknown。")
SCHEMA = {
    "type": "object",
    "properties": {
        "aspects": {"type": "array", "items": {
            "type": "object",
            "properties": {"aspect": {"type": "string"},
                           "winner": {"type": "string", "enum": ["P", "Q", "tie"]},
                           "evidence": {"type": "array", "items": {"type": "string"}}},
            "required": ["aspect", "winner", "evidence"], "additionalProperties": False}},
        "overall": {"type": "string", "enum": ["P", "Q", "tie"]},
        "guess": {"type": "string", "enum": ["P", "Q", "unknown"]},
    },
    "required": ["aspects", "overall", "guess"], "additionalProperties": False,
}
METRICS = (("check_pass", "check.py 通過數"), ("cost_usd", "花費（美元）"), ("duration_s", "耗時（秒）"),
           ("num_turns", "num_turns"), ("verify_rounds", "驗收輪數"), ("lines", "行數"))


# ---- 盲測 ----

def assign(seed, pair_index):
    """第一種順序裡 P、Q 各放哪一邊；第二種順序對調。"""
    first = random.Random(f"{seed}:{pair_index}").random() < 0.5
    return {"P": "base", "Q": "variant"} if first else {"P": "variant", "Q": "base"}


def strip_ticket(text):
    """只留標題與四段，checkbox 全部恢復未勾：執行備註、驗收結果、狀態會透露跑的過程。"""
    title = re.search(r"^title:\s*(.+)$", text, re.M)
    parts = [f"# {title.group(1).strip()}"] if title else []
    for name in TICKET_SECTIONS:
        m = re.search(rf"^## {re.escape(name)}\n.*?(?=^## |\Z)", text, re.M | re.S)
        if m:
            parts.append(re.sub(r"^(\s*)- \[x\]", r"\1- [ ]", m.group(0).strip(), flags=re.M))
    return "\n\n".join(parts) + "\n"


def forbidden_words(base, variant, archives):
    """P、Q 裡不能出現的字：所有變體名、場地、複本與存檔目錄。"""
    words = {base, variant} | {p.stem for p in (HERE / "variants").glob("*.sh")}
    for archive in archives:
        archive = Path(archive).expanduser()
        meta = json.loads((archive / "meta.json").read_text())
        words |= {str(archive.parent), meta["site"], meta["plugin"]}
    return sorted(w.lower() for w in words)


def build_review_dir(rdir, sides, criteria, forbidden=()):
    rdir.mkdir(parents=True)
    (rdir / "criteria.md").write_text(criteria)
    ignore = shutil.ignore_patterns(*CACHES)
    for label, archive in sides.items():
        snap, dest = Path(archive).expanduser() / "snapshot", rdir / label
        dest.mkdir()
        for name in SIDE_FILES:
            if (snap / name).is_dir():
                shutil.copytree(snap / name, dest / name, ignore=ignore)
            elif (snap / name).is_file():
                shutil.copy2(snap / name, dest / name)
        for ticket in sorted(snap.glob("tasks/task-*.md")):
            (dest / "tasks").mkdir(exist_ok=True)
            (dest / "tasks" / ticket.name).write_text(strip_ticket(ticket.read_text()))
    hits = []
    for p in (p for p in rdir.rglob("*") if p.is_file()):
        rel = str(p.relative_to(rdir))
        text = (rel + "\n" + p.read_text(errors="replace")).lower()
        hits += [rel] if any(w in text for w in forbidden) else []
    if hits:
        shutil.rmtree(rdir)
        sys.exit(f"P／Q 會洩漏變體或路徑，不審：{hits}")


def reviewer_argv(model):
    # --setting-sources "" 不載入使用者設定、CLAUDE.md 與已安裝的 plugin；--bare 只認 ANTHROPIC_API_KEY，OAuth 登入時不能用。
    return ["claude", "-p", "--model", model, "--tools", "Read,Glob,Grep", "--disable-slash-commands",
            "--no-session-persistence", "--setting-sources", "", "--output-format", "json",
            "--json-schema", json.dumps(SCHEMA), PROMPT]


def run_reviewer(rdir, model):
    out = subprocess.run(reviewer_argv(model), cwd=rdir, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    try:
        result = json.loads(out.stdout)
    except json.JSONDecodeError:
        result = {}
    if result.get("is_error") or "structured_output" not in result:
        sys.exit(f"審查失敗：{out.stdout[:500]} {out.stderr[:500]}")
    return result["structured_output"], result.get("total_cost_usd")


def default_review_root():
    return tempfile.mkdtemp(prefix="review-")


def review_pairs(pairs, criteria, base, variant, seed, records, root, model="opus", reviewer=run_reviewer):
    forbidden = forbidden_words(base, variant, [a for pair in pairs for a in pair])
    names = {"base": base, "variant": variant}
    for i, (base_archive, variant_archive) in enumerate(pairs):
        first = assign(seed, i)
        for criterion, text in criteria.items():
            for order, slots in ((1, first), (2, {"P": first["Q"], "Q": first["P"]})):
                rdir = Path(root) / f"r{i}-{criterion}-{order}"
                archives = {"base": base_archive, "variant": variant_archive}
                build_review_dir(rdir, {label: archives[side] for label, side in slots.items()}, text, forbidden)
                verdict, cost = reviewer(rdir, model)
                shutil.rmtree(rdir)
                # 審查完才揭曉：P、Q 換回變體名。
                mapping = {label: names[side] for label, side in slots.items()}
                rec = {"base_archive": str(base_archive), "variant_archive": str(variant_archive),
                       "criterion": criterion, "order": order, "mapping": mapping,
                       "winner": mapping.get(verdict["overall"], "tie"), "review": verdict, "cost_usd": cost}
                with open(records, "a") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def read_records(path):
    path = Path(path)
    return [json.loads(l) for l in path.read_text().splitlines()] if path.exists() else []


def summarize(records, variant):
    """每份標準：拿掉版的 (勝, 敗, 相當)。一對兩種順序都判同一邊才算勝負，其他算相當；只審了一種順序的不算。
    同一對重審過時以最後一次為準。"""
    verdicts = {}
    for r in records:
        verdicts.setdefault((r["criterion"], r["base_archive"], r["variant_archive"]), {})[r["order"]] = r["winner"]
    out = {c: [0, 0, 0] for c in LABELS}
    for (criterion, *_), by_order in verdicts.items():
        if set(by_order) != {1, 2}:
            continue
        a, b = by_order[1], by_order[2]
        slot = 2 if a != b or a == "tie" else (0 if a == variant else 1)
        out[criterion][slot] += 1
    return {c: tuple(v) for c, v in out.items()}


def principles_criteria(repo, commit):
    """principles 標準一律取 baseline commit 的〈設計〉〈測試〉，不從複本取。"""
    text = git(repo, "show", f"{commit}:{PRINCIPLES}")
    sections = [m.group(0).strip() for m in re.finditer(r"^## (設計|測試)\n.*?(?=^## |\Z)", text, re.M | re.S)]
    return "# 評分標準\n\n每一條列點是一個面向，逐項比較 P 與 Q。\n\n" + "\n\n".join(sections) + "\n"


# ---- 對照表 ----

def read_rows(results):
    with open(results) as f:
        return list(csv.DictReader(f, delimiter="\t"))


def ok_rows(rows, *variants):
    return {v: [r for r in rows if r["variant"] == v and r["status"] == OK] for v in variants}


def fmt(x):
    return f"{x:g}" if isinstance(x, float) else str(x)


def cell(values):
    if not values:
        return "—"
    return f"{fmt(statistics.median(values))}（{fmt(min(values))}～{fmt(max(values))}，{len(values)} 次）"


def table(rows, records, base, variant):
    ok = ok_rows(rows, base, variant)
    lines = [f"| 數字 | {base} | {variant} |", "|---|---|---|"]
    for key, label in METRICS:
        lines.append(f"| {label} | " + " | ".join(cell([float(r[key]) for r in ok[v]]) for v in (base, variant)) + " |")
    every = ok[base] + ok[variant]
    if every and all(int(r["check_total"]) - int(r["check_pass"]) <= 1 for r in every):
        lines.append("\n註：兩邊的 check.py 都近乎全過，這欄沒有鑑別力。")
    others = [r for r in rows if r["variant"] in (base, variant) and r["status"] != OK]
    if others:
        lines.append("\n不列入統計：")
        lines += [f"- {r['variant']} #{r['run']}：{r['status']}（{r['archive']}）" for r in others]
    lines.append(f"\n盲測（{variant} 對 {base}，兩種順序判同一邊才算勝負）：")
    for criterion, (win, lose, tie) in summarize(records, variant).items():
        lines.append(f"- {LABELS[criterion]}：勝 {win}／敗 {lose}／相當 {tie}")
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("results")
    p.add_argument("--variant", required=True)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--table-only", action="store_true")
    args = p.parse_args(argv)
    base, rows = "baseline", read_rows(args.results)
    records = Path(args.results).with_suffix(".reviews.jsonl")
    ok = ok_rows(rows, base, args.variant)
    batches = {(r["commit"], r["site"]) for r in ok[base] + ok[args.variant]}
    if len(batches) > 1:
        sys.exit(f"結果檔混了不同 commit 或場地的列，不比：{sorted(batches)}；每批用各自的 --results")
    if not args.table_only:
        pairs = [(Path(a["archive"]), Path(b["archive"])) for a, b in zip(ok[base], ok[args.variant])]
        if pairs:
            criteria = {"neutral": NEUTRAL, "principles": principles_criteria(REPO, ok[base][0]["commit"])}
            root = default_review_root()
            try:
                review_pairs(pairs, criteria, base, args.variant, args.seed, records, root)
            finally:
                shutil.rmtree(root, ignore_errors=True)
    print(table(rows, read_records(records), base, args.variant))

if __name__ == "__main__":
    main()
