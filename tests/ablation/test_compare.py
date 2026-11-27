"""盲測與對照表：寫死的結果檔、審查紀錄與假審查者，不叫 claude。"""
import json
import subprocess
from pathlib import Path

import pytest

import ablate
import compare

REPO = Path(__file__).resolve().parents[2]
TICKET = """---
id: 1
title: 新增乘法函式 mul
status: Verified
dependencies: []
---

## 背景
需要乘法。

## 目標
`mul(a, b)`。

## 做法
加在 `src/calc/__init__.py`。

## Test 方法
- [x] `uv run pytest -q` 全綠

## 執行備註
### 決策
選了 baseline 的寫法，路徑 {site}

## 結論
## 驗收結果
### 第 1 輪（2026-01-01）
- [x] 通過
"""


def make_archive(root, name, site, body):
    archive = root / name
    files = {
        "snapshot/src/calc/__init__.py": body,
        "snapshot/src/calc/__pycache__/x.pyc": f"{site}",
        "snapshot/tests/test_calc.py": "def test_mul():\n    assert True\n",
        "snapshot/.pytest_cache/v": "x",
        "snapshot/.venv/bin/python": "x",
        "snapshot/.git/HEAD": "ref",
        "snapshot/pyproject.toml": '[project]\nname = "calc"\n',
        "snapshot/tasks/task-1-mul.md": TICKET.format(site=site),
        "snapshot/tasks/INDEX.md": "| 1 | mul | Verified |\n",
        "meta.json": json.dumps({"site": site, "plugin": f"{root}/plugin"}),
    }
    for rel, text in files.items():
        (archive / rel).parent.mkdir(parents=True, exist_ok=True)
        (archive / rel).write_text(text)
    return archive


@pytest.fixture
def pair(tmp_path):
    base = make_archive(tmp_path / "store", "baseline-1", "/sites/aaaa", "def mul(a, b):\n    return a * b\n")
    variant = make_archive(tmp_path / "store", "no-principles-1", "/sites/bbbb", "def mul(a, b):\n    return a*b\n")
    return base, variant


def test_different_seeds_give_different_assignments():
    assert compare.assign(1, 0) != compare.assign(2, 0)
    assert compare.assign(1, 0) == compare.assign(1, 0)
    assert sorted(compare.assign(1, 0).values()) == ["base", "variant"]


def test_review_dir_is_blind(pair, tmp_path):
    base, variant = pair
    rdir = tmp_path / "review"
    compare.build_review_dir(rdir, {"P": base, "Q": variant}, "標準")
    names = {p.name for p in rdir.rglob("*")}
    assert not names & {"__pycache__", ".pytest_cache", ".venv", ".git"}
    assert sorted(p.name for p in rdir.iterdir()) == ["P", "Q", "criteria.md"]
    for side in ("P", "Q"):
        assert (rdir / side / "src/calc/__init__.py").exists()
        assert (rdir / side / "pyproject.toml").exists()
        ticket = (rdir / side / "tasks/task-1-mul.md").read_text()
        assert "## Test 方法" in ticket and "## 背景" in ticket
        assert "執行備註" not in ticket and "驗收結果" not in ticket and "status:" not in ticket
        assert "- [x]" not in ticket
    forbidden = ["baseline", "no-principles", "/sites/aaaa", "/sites/bbbb", str(base), str(variant), str(tmp_path / "store")]
    hits = subprocess.run(["/usr/bin/grep", "-rliF", *sum((["-e", f] for f in forbidden), []), str(rdir)],
                          capture_output=True, text=True)
    assert hits.returncode == 1, hits.stdout


def test_leak_is_refused(pair, tmp_path):
    base, variant = pair
    (base / "snapshot/src/calc/__init__.py").write_text("# copied from /sites/aaaa\n")
    with pytest.raises(SystemExit):
        compare.build_review_dir(tmp_path / "review", {"P": base, "Q": variant}, "標準",
                                 forbidden=compare.forbidden_words("baseline", "no-principles", [base, variant]))


def test_reviewer_command_is_read_only_and_outside_repo():
    argv = compare.reviewer_argv("opus")
    assert argv[argv.index("--tools") + 1] == "Read,Glob,Grep"
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert {"--disable-slash-commands", "--no-session-persistence"} <= set(argv)
    assert argv[argv.index("--model") + 1] == "opus"
    root = Path(compare.default_review_root()).resolve()
    root.rmdir()
    assert REPO not in root.parents and root != REPO


def fake_reviewer(verdicts):
    """依序回傳寫死的審查輸出；每次被叫時記下工作目錄裡 P、Q 各是哪一份。"""
    calls = []

    def review(rdir, model):
        calls.append((rdir / "P/src/calc/__init__.py").read_text())
        overall = verdicts[len(calls) - 1]
        return {"aspects": [{"aspect": "可讀性", "winner": overall, "evidence": ["P/src/calc/__init__.py:1"]}],
                "overall": overall, "guess": "P"}, 0.5

    review.calls = calls
    return review


def test_reveal_and_summary_with_fake_reviewer(pair, tmp_path):
    base, variant = pair
    records = tmp_path / "reviews.jsonl"
    # 每份標準兩種順序；neutral 兩次都選 P（對調後 P 是不同的變體）→ 相當；principles 都選放 baseline 的那邊 → baseline 勝。
    first = compare.assign(7, 0)
    base_label = "P" if first["P"] == "base" else "Q"
    other = "Q" if base_label == "P" else "P"
    review = fake_reviewer(["P", "P", base_label, other])
    compare.review_pairs([(base, variant)], {"neutral": "N", "principles": "R"}, "baseline", "no-principles",
                         seed=7, records=records, root=tmp_path / "work", reviewer=review)
    assert len(review.calls) == 4
    assert review.calls[0] != review.calls[1]
    lines = [json.loads(l) for l in records.read_text().splitlines()]
    assert [(l["criterion"], l["order"]) for l in lines] == [("neutral", 1), ("neutral", 2), ("principles", 1), ("principles", 2)]
    assert lines[0]["mapping"] == {k: ("baseline" if v == "base" else "no-principles") for k, v in first.items()}
    assert lines[2]["winner"] == "baseline" and lines[3]["winner"] == "baseline"
    assert lines[0]["review"]["aspects"][0]["evidence"] == ["P/src/calc/__init__.py:1"]
    assert compare.summarize(lines, "no-principles") == {"neutral": (0, 0, 1), "principles": (0, 1, 0)}


def record(criterion, order, winner, base="b1", variant="v1"):
    return {"base_archive": base, "variant_archive": variant, "criterion": criterion, "order": order, "winner": winner}


def test_summary_needs_both_orders_to_agree():
    lines = [record("neutral", 1, "no-principles"), record("neutral", 2, "no-principles"),
             record("neutral", 1, "no-principles", "b2", "v2"), record("neutral", 2, "tie", "b2", "v2"),
             record("neutral", 1, "baseline", "b3", "v3"), record("neutral", 2, "no-principles", "b3", "v3"),
             record("neutral", 1, "baseline", "b4", "v4"),
             record("principles", 1, "baseline"), record("principles", 2, "baseline")]
    assert compare.summarize(lines, "no-principles") == {"neutral": (1, 0, 2), "principles": (0, 1, 0)}


ROWS = [
    # variant run status check_pass check_total cost duration turns rounds lines
    ("baseline", 1, "正常", 20, 20, 10.0, 600, 30, 4, 200),
    ("baseline", 2, "正常", 19, 20, 30.0, 900, 50, 6, 260),
    ("baseline", 3, "正常", 20, 20, 20.0, 700, 40, 5, 230),
    ("baseline", 4, "撞預算", 3, 20, 60.0, 2000, 90, 1, 100),
    ("no-principles", 1, "正常", 20, 20, 12.0, 650, 35, 4, 300),
    ("no-principles", 2, "正常", 18, 20, 16.0, 750, 45, 6, 340),
    ("no-principles", 3, "無效", 0, 0, 1.0, 10, 2, 0, 0),
]


def write_results(path, rows=ROWS):
    for variant, n, status, cp, ct, cost, dur, turns, rounds, lines in rows:
        ablate.append_row(path, {"variant": variant, "run": n, "commit": "c", "site": "shop", "claude_version": "v",
                                 "main_model": "m", "models": "m", "status": status, "check_pass": cp, "check_total": ct,
                                 "cost_usd": cost, "duration_s": dur, "num_turns": turns, "verify_rounds": rounds,
                                 "lines": lines, "archive": f"/store/{variant}-{n}"})


def test_table_uses_only_ok_rows_with_median_range_count(tmp_path):
    results = tmp_path / "runs.tsv"
    write_results(results)
    out = compare.table(compare.read_rows(results), [], "baseline", "no-principles")
    assert "| 花費（美元） | 20（10～30，3 次） | 14（12～16，2 次） |" in out
    assert "| check.py 通過數 | 20（19～20，3 次） | 19（18～20，2 次） |" in out
    assert "| 行數 | 230（200～260，3 次） | 320（300～340，2 次） |" in out
    assert "baseline #4：撞預算" in out and "no-principles #3：無效" in out
    assert "沒有鑑別力" not in out


def test_table_flags_check_without_discrimination(tmp_path):
    results = tmp_path / "runs.tsv"
    write_results(results, [r for r in ROWS if r[3] >= 19])
    assert "沒有鑑別力" in compare.table(compare.read_rows(results), [], "baseline", "no-principles")


def test_table_prints_blind_summary(tmp_path):
    results = tmp_path / "runs.tsv"
    write_results(results)
    lines = [record("neutral", 1, "no-principles"), record("neutral", 2, "no-principles")]
    out = compare.table(compare.read_rows(results), lines, "baseline", "no-principles")
    assert "中立標準：勝 1／敗 0／相當 0" in out
    assert "principles 標準：勝 0／敗 0／相當 0" in out


def test_principles_criteria_come_from_base_commit_design_and_testing():
    text = compare.principles_criteria(REPO, "HEAD")
    assert "## 設計" in text and "## 測試" in text and "## 交付" not in text


def test_mixed_batches_are_refused(tmp_path):
    results = tmp_path / "runs.tsv"
    write_results(results)
    rows = (results.read_text().splitlines())
    rows[-2] = rows[-2].replace("\tc\tshop\t", "\tother\tshop\t")
    results.write_text("\n".join(rows) + "\n")
    with pytest.raises(SystemExit, match="不同 commit"):
        compare.main([str(results), "--variant", "no-principles", "--table-only"])


def test_archive_paths_under_home_stay_tilde_in_records(tmp_path, monkeypatch):
    # 結果檔進公開 repo：存檔路徑以 ~/ 記錄，讀的時候才展開，審查紀錄裡不出現家目錄的絕對路徑。
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    make_archive(home / "store", "baseline-1", "/sites/aaaa", "def mul(a, b):\n    return a * b\n")
    make_archive(home / "store", "no-principles-1", "/sites/bbbb", "def mul(a, b):\n    return a*b\n")
    records = tmp_path / "reviews.jsonl"
    compare.review_pairs([(Path("~/store/baseline-1"), Path("~/store/no-principles-1"))], {"neutral": "N"},
                         "baseline", "no-principles", seed=0, records=records, root=tmp_path / "work",
                         reviewer=fake_reviewer(["P", "P"]))
    text = records.read_text()
    assert str(home) not in text
    assert [json.loads(l)["base_archive"] for l in text.splitlines()] == ["~/store/baseline-1"] * 2
