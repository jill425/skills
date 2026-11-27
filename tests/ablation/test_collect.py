"""收集：對預先建好的場地快照與 stream-json 樣本（取自真實的 claude -p 輸出）算一列，不跑 claude。"""
import json
import shutil
from pathlib import Path

import ablate

FIXTURES = Path(__file__).parent / "fixtures"
ORIGINAL = "# 開發原則\n\n## 設計\n\n- **簡單優先**：跟最小改動衝突時選 code 比較少的做法。\n"
NEUTRAL = "# 開發原則（無）\n"
META = {"variant": "v", "run": 1, "commit": "abc", "site": "calc", "claude_version": "9.9", "archive": "/a"}


def tool_result_line(content, timestamp):
    return json.dumps({"type": "user", "timestamp": timestamp, "message": {"role": "user", "content": [
        {"type": "tool_result", "tool_use_id": "t1", "content": content}]}}, ensure_ascii=False)


def build_archive(tmp_path, stream="stream-ok.jsonl", principles=NEUTRAL):
    a = tmp_path / "archive"
    for rel, text in {
        "snapshot/src/calc/__init__.py": "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n",
        "snapshot/src/calc/notes.txt": "not python\nnot counted\n",
        "snapshot/tests/test_calc.py": "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
        "snapshot/tasks/task-1-mul.md": "## 驗收結果\n\n### 第 1 輪（2026-01-01）\nx\n### 第 2 輪（2026-01-02）\n#### 第 9 輪 不算\n",
        "snapshot/tasks/task-2-square.md": "## 驗收結果\n\n### 第 1 輪（2026-01-02）\n",
        "snapshot/tasks/INDEX.md": "### 第 1 輪 看板不算\n",
        "check.txt": "PASS  單 1 完成\nPASS  單 2 完成\nFAIL  單 3 卡住  (x)\n\n1 項未過\n",
        # 主線用 Read（list、帶行號前綴），subagent 用 Bash cat（str，連同別的檔一起印）。
        "records/s1.jsonl": tool_result_line([{"type": "text", "text": "     1\t" + principles.splitlines()[0]}],
                                             "2026-01-01T00:00:00.000Z"),
        # subagent 最後一筆在 2 分 5 秒後：耗時取紀錄的時間跨度。
        "records/s1/subagents/agent-a.jsonl": tool_result_line("# other file\n" + principles + "# more\n",
                                                               "2026-01-01T00:02:05.400Z"),
    }.items():
        (a / rel).parent.mkdir(parents=True, exist_ok=True)
        (a / rel).write_text(text)
    shutil.copy(FIXTURES / stream, a / "stream.jsonl")
    return a


def edit_result(archive, **changes):
    lines = (archive / "stream.jsonl").read_text().splitlines()
    out = []
    for line in lines:
        event = json.loads(line)
        if event["type"] == "result":
            event.update(changes)
        out.append(json.dumps(event, ensure_ascii=False))
    (archive / "stream.jsonl").write_text("\n".join(out) + "\n")


def collect(archive, plugin="/plugin-copy", expected=NEUTRAL):
    return ablate.collect(archive, plugin, expected, ORIGINAL, META)


def test_collect_fields_match_hand_count(tmp_path):
    row, detail = collect(build_archive(tmp_path))
    assert row == {**META,
                   "main_model": "claude-haiku-5-5", "models": "claude-haiku-5-5", "status": "正常",
                   "check_pass": 2, "check_total": 3,
                   "cost_usd": 0.007494100000000001, "duration_s": 125, "num_turns": 1,
                   "verify_rounds": 3, "lines": 7}
    assert detail == {"jill425_plugin_paths": ["/plugin-copy"], "principles_reads": 2, "principles_original_seen": False}


def test_several_results_sum_turns_and_take_last_cost(tmp_path):
    archive = build_archive(tmp_path)
    lines = (archive / "stream.jsonl").read_text().splitlines()
    result = json.loads(lines[-1])
    later = {**result, "num_turns": 4, "total_cost_usd": 3.25, "modelUsage": {**result["modelUsage"], "claude-opus-5-5": {}}}
    (archive / "stream.jsonl").write_text("\n".join(lines + [json.dumps(later)]) + "\n")
    row, _ = collect(archive)
    assert (row["num_turns"], row["cost_usd"], row["models"]) == (5, 3.25, "claude-haiku-5-5,claude-opus-5-5")


def test_budget_sample_is_budget(tmp_path):
    row, _ = collect(build_archive(tmp_path, "stream-budget.jsonl"))
    assert (row["status"], row["cost_usd"]) == ("撞預算", 0.0049838999999999994)


def test_is_error_sample_is_error(tmp_path):
    archive = build_archive(tmp_path)
    edit_result(archive, is_error=True, subtype="error_during_execution")
    assert collect(archive)[0]["status"] == "is_error"


def test_plugin_path_mismatch_is_invalid(tmp_path):
    row, detail = collect(build_archive(tmp_path), plugin="/another-copy")
    assert row["status"] == "無效"
    assert detail["jill425_plugin_paths"] == ["/plugin-copy"]


def test_reading_original_principles_in_ablated_run_is_invalid(tmp_path):
    row, detail = collect(build_archive(tmp_path, principles=ORIGINAL))
    assert row["status"] == "無效"
    assert detail["principles_original_seen"] is True


def test_never_reading_principles_is_invalid(tmp_path):
    archive = build_archive(tmp_path)
    shutil.rmtree(archive / "records")
    (archive / "records").mkdir()
    assert collect(archive)[0]["status"] == "無效"


def test_baseline_reading_original_is_valid(tmp_path):
    row, detail = collect(build_archive(tmp_path, principles=ORIGINAL), expected=ORIGINAL)
    assert row["status"] == "正常"
    assert detail["principles_reads"] == 1


def test_append_row_writes_header_once(tmp_path):
    row, _ = collect(build_archive(tmp_path))
    results = tmp_path / "results" / "runs.tsv"
    ablate.append_row(results, row)
    ablate.append_row(results, {**row, "run": 2})
    lines = results.read_text().splitlines()
    assert lines[0].split("\t") == list(ablate.COLUMNS)
    assert [l.split("\t")[1] for l in lines[1:]] == ["1", "2"]
    assert lines[1].split("\t")[ablate.COLUMNS.index("cost_usd")] == "0.007494100000000001"


def test_archive_under_home_is_written_with_tilde(tmp_path, monkeypatch):
    # 結果檔進公開 repo：家目錄底下的存檔路徑寫成 ~/…，不露出本機使用者名稱；家目錄外的照原樣。
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    assert ablate.home_relative(tmp_path / "home" / ".cache" / "x-1") == "~/.cache/x-1"
    assert ablate.home_relative(tmp_path / "elsewhere" / "x-1") == str(tmp_path / "elsewhere" / "x-1")
