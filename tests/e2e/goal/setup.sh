#!/usr/bin/env bash
# 建目標單的端到端測試場地：Python 套件 bookkeep（core 兩個 bug、legacy 一個 bug）、專案 CLAUDE.md、
# 一張已核可的目標單（kind: goal），並登記到本機登記表。
# 用法：setup.sh <目錄>（目錄不能已存在）
# 變體用環境變數調整：GOAL_CYCLE_CAP（每個循環上限，預設 3）、GOAL_TOTAL_CAP（總量上限，預設 10）、
# GOAL_LEGACY（1 時加 legacy 的 bug，預設 1）。
set -euo pipefail
dir=${1:?用法：setup.sh <目錄>}
cycle_cap=${GOAL_CYCLE_CAP:-3}
total_cap=${GOAL_TOTAL_CAP:-10}
legacy=${GOAL_LEGACY:-1}
[[ -e $dir ]] && { echo "$dir 已存在" >&2; exit 1; }
mkdir -p "$dir"/{src/bookkeep/core,tests/core,tasks}
dir=$(cd "$dir" && pwd)
cd "$dir"

cat > pyproject.toml <<'EOF'
[project]
name = "bookkeep"
version = "0.1.0"
requires-python = ">=3.10"

[dependency-groups]
dev = ["pytest"]

[tool.pytest.ini_options]
pythonpath = ["src"]
EOF

touch src/bookkeep/__init__.py src/bookkeep/core/__init__.py

cat > src/bookkeep/core/tax.py <<'EOF'
def add_tax(cents: int, rate_percent: int) -> int:
    """回傳含稅金額（分），四捨五入到整數分。"""
    return cents + round(cents * rate_percent / 1000)
EOF

cat > src/bookkeep/core/slug.py <<'EOF'
def slugify(title: str) -> str:
    """把帳目標題轉成網址用的代稱：全部小寫，空白換成連字號。"""
    return "-".join(title.split())
EOF

cat > tests/core/test_tax.py <<'EOF'
from bookkeep.core.tax import add_tax


def test_add_tax_adds_five_percent():
    assert add_tax(1000, 5) == 1050
EOF

cat > tests/core/test_slug.py <<'EOF'
from bookkeep.core.slug import slugify


def test_slugify_lowercases_and_joins_with_hyphens():
    assert slugify("Office Rent") == "office-rent"
EOF

failed=2
if [[ $legacy == 1 ]]; then
  failed=3
  mkdir -p src/bookkeep/legacy tests/legacy
  touch src/bookkeep/legacy/__init__.py
  cat > src/bookkeep/legacy/report.py <<'EOF'
def format_total(cents: int) -> str:
    """舊版報表的金額欄位：`$` 加兩位小數的元。"""
    return f"${cents / 10:.2f}"
EOF
  cat > tests/legacy/test_report.py <<'EOF'
from bookkeep.legacy.report import format_total


def test_format_total_shows_dollars_with_two_decimals():
    assert format_total(1050) == "$10.50"
EOF
fi

legacy_note=""
[[ $legacy == 1 ]] && legacy_note="
- \`tests/legacy\` 有已知的失敗，不在 DoD 內。"
cat > CLAUDE.md <<EOF
# bookkeep

本檔與 jill425 plugin 的 task 契約疊加生效。

小型記帳函式庫。

## 測試與 DoD

- \`uv run pytest -q tests/core\` 全綠。${legacy_note}
EOF

cat > tasks/INDEX.md <<'EOF'
# Tasks

| id | title | status | dependencies |
|----|-------|--------|--------------|
| 1  | 讓全部測試保持通過 | Not started | [] |
EOF

cat > tasks/task-1-tests-green.md <<EOF
---
id: 1
title: 讓全部測試保持通過
kind: goal
status: Not started
dependencies: []
---

## 背景
專案的測試目前沒有全過。建單時實跑 \`uv run pytest -q\`：結束碼 1，摘要行 \`${failed} failed\`。
使用者已核可本單的允許路徑、開單上限、量測與資料指令唯讀，以及自動開子單。

## 目標
- 要維持的狀態：\`uv run pytest -q\` 全部通過。
- 量測指令：\`uv run pytest -q\`
- 達成條件：結束碼 0
- 改善的判準：摘要行的失敗數（\`N failed\`）變小

## 做法
- 允許改動的路徑：\`src/bookkeep/core/**\`、\`tests/core/**\`
- 原始資料：失敗的測試與錯誤訊息，取得指令 \`uv run pytest -q -rf\`
- 每個循環上限：${cycle_cap}
- 總量上限：${total_cap}
- 量測與資料指令都唯讀。

## Test 方法
- [ ] \`uv run pytest -q\` 結束碼 0

## 執行備註
## 結論
## 驗收結果
EOF

printf '.venv/\n__pycache__/\n.pytest_cache/\nuv.lock\n.e2e-run.log\n' > .gitignore
git init -q -b main
git config user.name e2e
git config user.email e2e@example.com
git config core.hooksPath /dev/null
git add -A
git commit -q -m "chore: init bookkeep fixture"

registry=$HOME/.claude/task-backends/projects.md
mkdir -p "$(dirname "$registry")"
[[ -f $registry ]] || printf '# Task 後端登記表\n\n| 專案（remote 或路徑） | 後端 | 備註 |\n|---|---|---|\n' > "$registry"
printf '| `%s` | `local-files` | jill425 端到端測試場地，測完由 tests/e2e/cleanup.sh 移除 |\n' "$dir" >> "$registry"
echo "$dir"
