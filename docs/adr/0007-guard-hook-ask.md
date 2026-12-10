# 0007 破壞性操作用 PreToolUse hook 回 ask

狀態：採用

## 背景

invariant 4（破壞性操作先問人）原本只有文字。無人值守時沒有東西擋得住 agent 自己判斷「這次沒關係」。

## 決定

`hooks/guard.sh` 掛在 PreToolUse，偵測到下面的操作時回 `permissionDecision: ask`：

- Bash：`rm -rf`、`git push --force`、`git reset --hard`、刪分支。
- 名稱帶資料庫引擎的 MCP 工具（`mssql`、`postgres`、`sqlite` 等）：輸入裡有寫入或 DDL 的 SQL。

回 ask 之後的結果依模式而定：

- 有人在場：跳出確認。
- `claude -p` 沒人能回答：官方文件寫 Claude Code 拒絕這個呼叫，理由回給 agent，agent 照契約把單記為卡住。
- auto 模式、bypassPermissions：官方文件沒寫 hook 的 ask 在這兩個模式下怎麼處理。bypassPermissions 直接回 deny；auto 模式沒有實測過。
- `JILL425_GUARD=deny`：一律回 deny。無人值守的執行都設它（README〈無人值守〉、`tests/e2e/run.sh`、`tests/ablation/ablate.py`），結果不必依賴上面沒寫明的行為。

目標都在 scratchpad 或暫存目錄裡面的 `rm -rf` 放行，因為契約要求在 scratchpad 開 worktree、用完移除；路徑裡有 `..` 的、整個暫存目錄本身（`/tmp`、`/tmp/*`、scratchpad 根目錄）都不算。bypassPermissions 下的拒絕理由要 agent 請使用者自己跑那個指令。設 `JILL425_GUARD=off` 可關閉。

## 取捨

- **它是絆線，不是安全邊界。** 只比對常見的寫法，包含 `/bin/rm`、`bash -c "…"`、`git -c k=v`、`push +main` 這類變體；用變數、python、別的工具（`find -delete`、`git clean`）就繞得過，再加規則也追不完。安全邊界靠沙箱或 devcontainer、權限規則與帳號權限，README〈無人值守〉寫了怎麼設。攔得到與攔不到的寫法都列在 `tests/hooks/test_guard.py`。
- 用規則比對指令字串：寫在引號裡的文字（例如 commit 訊息裡出現 `rm -rf`）也可能觸發，用變數組出來的路徑（`rm -rf "$DIR"`）當成不在暫存目錄。例外是看得出值的變數：同一個指令裡在指令開頭的位置用字面的絕對路徑指定、只指定一次、沒有 `unset`（`S=/tmp/rv1 && … && rm -rf $S`），照它的值判斷。起因：審查者照契約在暫存目錄開 worktree，用變數記路徑，收尾的 `rm -rf $S` 被擋，暫存目錄就留在原地。
- 反引號裡的命令替換不拆開比對：用 heredoc 寫 Markdown 時，行內程式碼會被當成指令。
- DB 寫入與 DDL 只攔一小部分：走 Bash 的資料庫 CLI（`psql`、`sqlcmd`）不攔，MCP 工具也只在名稱帶資料庫引擎、輸入裡看得到 SQL 時才攔。hook 分不出本機開發庫與正式庫，而契約允許寫本機開發庫；攔寬了，每次建表、塞測試資料都要問。所以 invariant 5（正式環境只讀）要靠不給 agent 正式環境的寫入帳號。
- 出處：code.claude.com/docs/en/hooks.md（permissionDecision、permissionDecisionReason、matcher 的寫法）、headless.md（`-p` 沒人能回答時拒絕）。
