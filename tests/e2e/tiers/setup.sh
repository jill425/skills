#!/usr/bin/env bash
# 基本場地的變體：多一張檔次是輕的純文件單（#4，相依 #1），用來驗執行者照單上的檔次跳過或執行檢查。
# #1、#2 沒寫檔次，照契約是一般。用法：setup.sh <目錄>（目錄不能已存在）
set -euo pipefail
"$(dirname "${BASH_SOURCE[0]}")/../setup.sh" "$@" >/dev/null
cd "$1"

cat > tasks/task-4-readme.md <<'TICKET'
---
id: 4
title: 在 README 寫上 mul 的用法
status: Not started
dependencies: [1]
---

## 背景
函式庫沒有 README，使用者不知道 `mul` 怎麼呼叫。

## 目標
`README.md` 有一段 `mul` 的用法，附一個可以照抄的例子。
- 範圍外：其他函式的說明、改任何程式或測試

## 做法
新增 `README.md`，只寫文字與範例。
- 檔次：輕，依據：只新增一份說明文件，沒有新增或改變函式、分支、查詢。

## Test 方法
- [ ] `grep -n "mul(3, 4)" README.md` 有輸出
- [ ] `git diff --name-only <基底>...HEAD -- . ':!tasks'` 只列出 `README.md`

## 執行備註
## 結論
## 驗收結果
TICKET
printf '| 4  | 在 README 寫上 mul 的用法 | Not started | [1] |\n' >> tasks/INDEX.md
git add tasks/task-4-readme.md tasks/INDEX.md
git commit -q -m "chore: add a light-tier docs ticket"
pwd
