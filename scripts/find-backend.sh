#!/usr/bin/env bash
# 認後端：在本機登記表找目前 repo 那一列（契約〈Task 後端〉）。只讀，不改登記表。
# 用法：find-backend.sh（在專案目錄裡跑）
# 鍵是 git remote get-url origin，沒有 remote 用 repo 根目錄的絕對路徑；有 remote 卻查無時再用本機路徑查一次。
# stdout 印命中的列。結束碼：0 命中一列、1 查無、2 命中多列、3 登記表不存在。
# 命中的是本機路徑、但專案已有 remote 時，stderr 提醒把那一列的鍵換成 remote。
set -uo pipefail
registry=${JILL425_REGISTRY:-$HOME/.claude/task-backends/projects.md}
[[ -f $registry ]] || { echo "登記表不存在：$registry" >&2; exit 3; }

remote=$(git remote get-url origin 2>/dev/null)
path=$(git rev-parse --show-toplevel 2>/dev/null || pwd -P)

lookup() { grep -F -- "| \`$1\` |" "$registry"; }

key=${remote:-$path}
rows=$(lookup "$key")
if [[ -z $rows && -n $remote ]]; then
  rows=$(lookup "$path")
  [[ -n $rows ]] && echo "命中的是本機路徑那一列；把它的鍵換成 remote：$remote" >&2
fi
[[ -n $rows ]] || { echo "查無：鍵 $key${remote:+（也查了 ${path}）}" >&2; exit 1; }
printf '%s\n' "$rows"
(( $(grep -c . <<<"$rows") == 1 )) || { echo "命中多列，不取第一列" >&2; exit 2; }
