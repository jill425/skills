# 規則 ↔ 強制方式（全域）

plugin 內建規則的強制方式。路徑相對本檔所在目錄。你自己新增的全域規則由 `jill425:rule-enforce` 記在本機的 `~/.claude/enforcement.md`，格式同本表。一列一條規則：誰在擋它、擋下過哪個真實的錯。只有「文件」的列表示還沒有東西強制，是下次 `jill425:rule-enforce` 優先處理的對象。

| 規則（出處） | 強制方式 | 怎麼驗它真的會擋 |
|---|---|---|
| commit 格式、subject ≤72 字元、全文 1–2 行、不加 trailer、單內 commit 帶 `#<id>`（契約〈git commit〉） | `../hooks/commit-check.sh`（PostToolUse）：agent commit 後檢查，不符就 exit 2 要它 amend。只看 agent 的 commit，不改任何 git 設定；`#<id>` 只在 repo 近 30 筆有帶時才提醒 | 在暫存 repo 由 agent 分別 commit `feat calc`、`#2 fix: a` 加兩行內文、帶 `Co-Authored-By:` 的訊息，hook 都應 exit 2 |
| 測試有鑑別力（`principles.md`〈交付〉TDD） | pytest 專案：`../scripts/verify-tdd.py`；其他框架：`tdd-evidence.md` 的手動步驟，由 tester 執行 | 在暫存 repo 加一個不依賴實作的測試（如 `assert add(2, 2) == 4` 配新增的 `mul`），腳本應判「拿掉實作照樣過」並 exit 1；參數化測試與落後的本機基底：`uv run --with pytest pytest tests/hooks/test_verify_tdd.py -q` |
| invariant 4 的 `rm -rf`、`git push --force`、`git reset --hard`、刪分支，以及經資料庫 MCP 工具的 SQL 寫入與 DDL（契約〈Invariants〉） | `../hooks/guard.sh`（PreToolUse）：回 ask，有人在場時跳出確認，`claude -p` 沒人能回答時被拒絕、理由回給 agent；bypassPermissions 或 `JILL425_GUARD=deny` 下回 deny。目標都在 scratchpad 或暫存目錄的 `rm -rf` 放行。它是絆線，只比對常見寫法；安全邊界靠沙箱、權限規則與帳號權限（`../README.md`〈無人值守〉）。走 Bash 的資料庫 CLI **仍只有文件** | `uv run --with pytest pytest tests/hooks -q`：該攔的每種寫法都回 ask，一般指令與暫存目錄的 `rm -rf` 放行，`JILL425_GUARD=deny` 時回 deny |
| 認後端時查到的是自己那一列（契約〈Task 後端〉） | `../scripts/find-backend.sh`：帶欄位邊界 grep 鍵，有 remote 查無時改查本機路徑，多列回結束碼 2。起因：task-4 前，5 輪 e2e 有 4 輪的主線只讀登記表檔頭，讀不到場地那一列 | 在暫存目錄建一份登記表，含前綴相同的路徑與重複的列，分別在命中、查無、多列、檔案不存在的 repo 跑，結束碼應為 0、1、2、3 |
| 驗收者、收尾審查者跟執行者用不同的模型（`dispatch.md`〈模型分配〉） | 文件；plugin 的 e2e 事後核對：`../tests/e2e/check.py` 讀每個 subagent 對話紀錄裡實際回應的模型，跟派它的執行者比。只在跑 e2e 時檢查，使用者的專案裡沒有東西強制。起因：本機設定寫 `inherit` 時驗收者會沿用執行者的模型，而原本只檢查 agent 自己記的模型名 | 把一份跑完的場地對話紀錄（`~/.claude/projects/<場地>/`）複製到暫存的 `$HOME`，把驗收者 `.jsonl` 裡的模型改成執行者的，`check.checker_models(<場地>, "驗收者")` 應回未過；沒改的那份應通過 |
| invariants 1–3、5–7、設計原則 | 文件（需判斷）；invariant 6 由各角色步驟的完成條件「指得出 `檔案:行`」檢查 | — |
