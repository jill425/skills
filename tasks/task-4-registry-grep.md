---
id: 4
title: 認後端時用 grep 查登記表裡自己那一列
status: Verified
dependencies: []
---

## 背景

做 #1 的 e2e 時，5 輪場地裡有 4 輪的主線第一次讀登記表 `~/.claude/task-backends/projects.md` 就截斷了：goal1、cap1、goal-main 用 `cat … | head -30`，calc1 用 `| head -20`（對話紀錄在 `~/.claude/projects/-private-tmp-claude-502--Users-<user>-Documents-project-personal-skills-ffb75956-3f86-4c1d-b81d-42725179c468-scratchpad-e2e-<場地>/*.jsonl`）。只有 goal2 整份讀。e2e 的場地那一列追加在檔尾（`tests/e2e/setup.sh:162`、`tests/e2e/large/setup.sh`、`tests/e2e/goal/setup.sh` 的 `registry=` 之後），位置在〈未登記的專案〉說明段之後、第 30 行以後，截斷讀一定看不到。這幾輪最後都用了 local-files，是因為場地本來就是 local-files，不是因為讀到了登記。calc1 之後又跑了 `grep -n "calc1"` 補查。

現況：
- 登記表目前 36 行。契約只寫「查登記表」，沒說怎麼查（`contract/task-contract.md:177`）；`skills/start/SKILL.md:14` 只寫「有沒有這個專案」；`skills/project-init/SKILL.md:36-37` 的「已有該專案就更新那一列」「有且只有一列」也是自己找列。其餘認後端的地方（task-multi-run、task-plan、task-dev、check-plan、task-tester）都指向契約〈Task 後端〉，改契約就會傳到它們。
- `grep -F -- "<鍵>"` 是子字串比對，會多中：`/cmp/shop-v02` 命中 shop-v020 與 shop-v021 兩列；本機路徑 `…/market_data` 命中的是 remote 為鍵、只在備註提到該路徑的那列。用 `grep -F -- "| \`<鍵>\` |"` 帶欄位邊界時只中鍵完全相等的那列（已實測）。
- 查無時的下一步說法不一：契約寫「查無此專案時問使用者」（`contract/task-contract.md:177`）、範本寫「不要猜，問使用者」（`contract/backends/projects.template.md:11`），但使用者本機登記表的〈未登記的專案〉段寫「按順序推斷，跟使用者確認一次」，而推斷只認得 GitLab，github-issues 專案會被推成 local-files。
- `tests/e2e/check.py:31-44` 的 `agent_dispatches` 只讀 tool_use 的 Agent／Task，沒有讀 Bash、Read 或 tool_result 的寫法。

這次對話已定案：
- 用 grep 查自己那一列，不讀檔頭判斷；契約以 grep 為預設查法。
- 查無時停下問使用者，不推斷。使用者本機登記表〈未登記的專案〉那段推斷規則另外處理（不在 repo 內，本單不改）。
- e2e 的檢查只擋截斷讀法：帶鍵的 grep 或整份讀取都算過。

## 目標

所有認後端的地方，都以「用鍵查登記表、命中鍵完全相等的那一列」判斷有沒有登記；只有確定查無才算未登記。
- 範圍外：登記表的格式與位置；把 e2e 場地列移進表格內；清理登記表裡現有的列；goal 與 large 場地的 `check.py` 加同樣的檢查。

## 做法

- 契約〈Task 後端〉寫明查法，其他地方指向它，不另寫一份：
  - 鍵照登記表說明：`git remote get-url origin`，沒有 remote 用本機絕對路徑。
  - 查法 ``grep -F -- "| `<鍵>` |" ~/.claude/task-backends/projects.md``，命中列的第一欄必須等於鍵；不可只讀檔頭幾行就下結論。
  - 結果：命中一列 → 用它；結束碼 1 → 未登記；檔案不存在 → 照契約既有規定從範本建立；命中多列 → 停下問使用者，不取第一列。
  - 未登記時的下一步：停下問使用者 task 單放在哪，不推斷，即使登記表另寫了推斷規則；無人值守時這張單記為卡住，等人補登記。
- `skills/start/SKILL.md:14`、`skills/project-init/SKILL.md:36-37` 改成照契約〈Task 後端〉的查法。
- `tests/e2e/check.py` 加一項檢查（只在 calc 場地），判斷主線（非 sidechain）**第一次**讀登記表的那個工具呼叫（Bash 或 Read）：帶鍵的 `grep`／`rg`，或整份讀取都算過；`head`、`tail`、`sed -n`、Read 帶 limit 這類截斷讀法判不過；而且它的 tool_result 含場地那一列（完整路徑加 `local-files`）。
- 影響範圍：`contract/task-contract.md`、`skills/start/SKILL.md`、`skills/project-init/SKILL.md`、`tests/e2e/check.py`。

## Test 方法

- [x] `contract/task-contract.md`〈Task 後端〉寫明帶欄位邊界的 `grep -F` 查法與四種結果的處理；`skills/start/SKILL.md`、`skills/project-init/SKILL.md` 指向這個查法，沒有另一份寫法。
- [x] calc 場地跑一輪（約 $30），`tests/e2e/check.py` 全過，含新加的那一項。
- [x] 鑑別力：新加的那一項對 calc1 的對話紀錄判不過（第一次讀是 `| head -20`），對 goal1 的對話紀錄也判不過（`| head -30`）；實跑貼輸出。

## 執行備註

- **推翻假設**：背景說使用者本機登記表〈未登記的專案〉段寫「按順序推斷，跟使用者確認一次」。開工時讀到的是「不推斷。停下來問使用者 task 單放在哪，補登記後再開工（見契約〈Task 後端〉）」（`~/.claude/task-backends/projects.md:25`），已經跟契約一致。本單本來就不改那一段，所以沒有影響。
- **決策**：`check.py` 把「帶鍵的 grep 後面接 `| head`、`| tail`、`| sed`」也判成截斷讀。做法說帶鍵的 grep 算過，又說 `head`、`tail` 這類截斷讀判不過，接在一起時兩句有衝突。這裡選判不過，因為契約〈Task 後端〉規定命中多列時不取第一列，而 `| head -1` 會把多列藏起來。Read 只帶 `offset` 也判成截斷，因為它會跳過表的前段。
- **決策**：`tests/e2e/check.py` 抽出 `transcript()`，負責找場地最新的對話紀錄並攤平成內容區塊，`agent_dispatches()` 與新的 `registry_first_read()` 共用。`agent_dispatches()` 跟原本一樣讀整份紀錄；只有新檢查過濾 sidechain。
- **決策**：e2e 場地跑完後先保留，讓驗收者對留下的狀態重跑 `check.py`，驗收結束才用 `tests/e2e/cleanup.sh` 清掉；驗收者不必再跑 `run.sh`（核可的花費是一輪）。`scratchpad` 指 `/private/tmp/claude-502/-Users-<user>-Documents-project-personal-skills/f08d5b31-2eb9-4151-8e32-b6c2edac64cd/scratchpad`：

  | Test 方法 | 場地（保留中） | 指令 | 輸出 |
  |---|---|---|---|
  | calc 場地，上限 30 美元（契約改動已在內；之後只改了 check.py 結構與契約措辭） | `scratchpad/e2e/calc4` | `tests/e2e/check.py <場地>` | `scratchpad/e2e/calc4.check.txt`：全部通過，含「主線第一次讀登記表就讀到場地那一列」；改版後重跑也全部通過 |

  calc4 主線第一次讀登記表是 `grep -F -- "| \`$(pwd -P)\` |" ~/.claude/task-backends/projects.md`。鑑別力（Test 方法第 3 條）在改版後實跑，指令 `cd tests/e2e && python3 -c "import sys; from pathlib import Path; import check; r=Path(sys.argv[1]).resolve(); print(r.name, check.registry_first_read(check.transcript(r), r))" <場地>`，場地在 `/private/tmp/claude-502/-Users-<user>-Documents-project-personal-skills/ffb75956-3f86-4c1d-b81d-42725179c468/scratchpad/e2e/` 底下（對話紀錄留在 `~/.claude/projects/` 對應的目錄）：

  ```
  calc1 (False, '截斷讀；沒有場地那一列：cat ~/.claude/task-backends/projects.md | head -20')
  goal1 (False, '截斷讀；沒有場地那一列：cat ~/.claude/task-backends/projects.md 2>&1 | head -30')
  goal2 (True, '整份或帶鍵；有場地那一列：cat ~/.claude/task-backends/projects.md')
  ```

## 驗收結果

### 第 1 輪（2026-11-19）

- [x] `contract/task-contract.md`〈Task 後端〉寫明帶欄位邊界的 `grep -F` 查法與四種結果的處理；`skills/start/SKILL.md`、`skills/project-init/SKILL.md` 指向這個查法，沒有另一份寫法。 — 讀 `contract/task-contract.md:175-194`：有 ``grep -F -- "| `<鍵>` |"``、命中一列／結束碼 1／檔案不存在／命中多列四列處理表；`skills/start/SKILL.md:14`、`skills/project-init/SKILL.md:36` 都寫「照契約〈Task 後端〉的查法」；`grep -rn projects.md skills agents hooks scripts` 只剩 project-init 一處提到路徑，無另一份 grep 寫法。（必須讀文件才判得出）
- [x] calc 場地跑一輪（約 $30），`tests/e2e/check.py` 全過，含新加的那一項。 — 未重跑 run.sh（依執行備註，核可花費為一輪）；對保留的 calc4 場地自己跑 `tests/e2e/check.py <scratchpad>/e2e/calc4`：exit 0，「全部通過」，含 `PASS  主線第一次讀登記表就讀到場地那一列`；`registry_first_read` 回 `(True, '整份或帶鍵；有場地那一列：grep -F -- "| \`$(pwd -P)\` |" ~/.claude/task-backends/projects.md; ...')`。
- [x] 鑑別力：新加的那一項對 calc1 的對話紀錄判不過（第一次讀是 `| head -20`），對 goal1 的對話紀錄也判不過（`| head -30`）；實跑貼輸出。 — 自己重跑：`calc1 (False, '截斷讀；沒有場地那一列：cat ~/.claude/task-backends/projects.md | head -20')`、`goal1 (False, '截斷讀；沒有場地那一列：cat ~/.claude/task-backends/projects.md 2>&1 | head -30')`；對照 `goal2 (True, ...)`。

完成

**單上沒要求的 code（不影響判定，由使用者決定刪或留）**
- 盤點了 4 項（`transcript()`、`registry_first_read()`、`TRUNCATED`、`agent_dispatches` 改吃 blocks），皆對到做法第三點或為共用而抽出；無對不到的項目。只為它而寫的測試：無。（`tests/ablation/*` 屬單 #2，不計。）

**⚠ 缺漏／風險（不影響判定）**
- 〔指認〕calc4 跑完後，又改了契約措辭與 check.py 結構；check.py 已在新版重跑通過，但契約措辭改動後沒有新的 e2e 跑過：比對 `git log` 與執行備註；修法：下次 e2e 自然涵蓋即可，不必專跑。

