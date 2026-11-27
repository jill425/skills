#!/usr/bin/env bash
# 目標單場地的小變體：只有 tests/core 的 2 個失敗（沒有 legacy），每個循環上限 1、總量上限 1。
# 用法：setup.sh <目錄>（目錄不能已存在）
set -euo pipefail
GOAL_CYCLE_CAP=1 GOAL_TOTAL_CAP=1 GOAL_LEGACY=0 exec "$(dirname "${BASH_SOURCE[0]}")/../goal/setup.sh" "$@"
