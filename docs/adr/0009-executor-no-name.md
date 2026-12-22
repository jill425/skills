# 0009 派執行者不帶 name，執行者在前景等結果

狀態：採用

## 背景

`task-multi-run` 派出的執行者有兩種失敗，在不同專案、不同日子重複發生：

- **報告送不回執行者**：執行者再派的審查者、攻擊者，`SubagentHandback` 回「the agent that spawned you is no longer running」，或報告改送到主線，主線只好一份一份轉發。兩輪實際執行共 26 個子 agent 全部失敗，兩輪的執行者都是主線帶 `name` 派出的；另一輪沒帶 `name`，30 個成功 28 個。`task-multi-run` 從沒要求給 `name`。
- **執行者提早結束回合**：執行者把測試丟到背景，寫「Waiting for the full test run.」就結束回合，測試跑完的通知要等別人傳訊息才被處理，一張單白等一個多小時；另一輪則是在 `simplify` 摘要後就結束，沒做 push。當時 `task-dev` 的回歸寫的是「在背景跑」。

2×2 實驗（Claude Code 2.1.332，`claude --bg` 互動 session，開 `CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1`，全用 haiku）：主線派一個執行者，執行者再派一個子 agent 跑 `uuidgen` 交回輸出，執行者事先不可能知道這個值。

| | 子 agent 前景派 | 子 agent 背景派 |
|---|---|---|
| 執行者帶 `name`（成為 `in_process_teammate`） | 交件連 3 次失敗，執行者 `GOT=NONE` | 值送到主線，執行者 `GOT=NONE` |
| 執行者不帶 `name`（一般 subagent） | 值送到執行者 | 值送到執行者 |

`claude -p` 下帶 `name` 不會變成 teammate，所以用 `-p` 重現不了。

## 決定

- `dispatch.md`〈慣例〉9：派會再派 subagent 的角色（執行者、開單者）不帶 `name`，續送訊息用 Agent 回傳的 agent id。`hooks/agent-name-check.sh`（PreToolUse，`Agent|Task`）只看這次呼叫的 `tool_input`：帶 `name`，且 prompt 是 task-multi-run 給這兩種角色的 brief（含 `jill425:task-dev`，或同時含 `task-plan/SKILL.md` 與〈從目標單開子單〉），就 deny。
- `dispatch.md`〈慣例〉10：subagent 結束回合就是交回，要用結果的指令在前景跑。`hooks/executor-stop-check.sh` 在 task-dev 執行者沒用〈交回〉格式就交件或結束回合時擋下：
  - PreToolUse（`SubagentHandback`）：交件內容沒有「結果：完成｜等待決定」就 deny。互動 session 裡背景 subagent 靠這個工具交件，交出去主線就收到了。實測：只掛 SubagentStop 時，執行者先交出「Waiting for the background sleep.」，主線當下收到；SubagentStop 擋下後它補寫了〈交回〉文字，卻沒再呼叫 `SubagentHandback`，主線始終沒收到。
  - SubagentStop：前景或 `claude -p` 的 subagent 以最後的文字當報告，結束回合時回 `decision: block`。
  - 認執行者：叫用過 `Skill` `jill425:task-dev`，或讀過 `skills/task-dev/SKILL.md` 而且 brief 含 `jill425:task-dev`（`task-multi-run` 允許叫不到 skill 時讀檔照做；只看讀檔會把審查者、回顧彙整者誤認成執行者）。
  - 已交回：`last_assistant_message`、最後一段 text、最後一則非自動通知（系統通知、hook 回饋）的使用者訊息之後的 `SubagentHandback`，任一則有「結果：完成」，或有「結果：等待決定」加上寫了問題的「等待決定：」一行（〈交回〉格式）。只看最後一段 text 會誤擋用 `SubagentHandback` 交回、之後又寫一句過渡話的執行者；不限定在最後一則訊息之後，舊的交回會讓又被叫回來做事的執行者被誤放行。要求「等待決定：」一行，是因為實測時 haiku 被擋後只在原句前加「結果：等待決定」就再交一次。
  - 同一個 agent 連擋 3 次後放行並歸零，避免 agent 不會交回時無限迴圈；上次擋下超過 5 分鐘才又停住，表示中間做了事，從頭算。3 次與 5 分鐘這兩個數字理由待作者確認。
- 撤回的方案：子 agent 把報告寫進檔、派的一方讀檔，另配一支擋「巢狀派工的 brief 沒寫報告檔路徑」的 hook。根因確認是 `name` 之後就不需要；它會讓每個巢狀派工多一步，還要改 `slice-check`、`code-impact`、`task-checker`、`task-tester` 的交付方式。

## 取捨

- 停住檢查靠讀 subagent 的對話紀錄判斷身分與是否交回，依賴紀錄的位置與欄位（`agent_transcript_path`、`message.content`、`SubagentHandback` 的 `input.message`），平台改格式時會失效；失效時放行，不會擋錯人。
- 在本機 823 份碰過 task-dev 的 subagent 紀錄上重放最後一次停住：擋下 3 份，分別是漏做收尾、額度用完、被叫回續做後沒用〈交回〉格式結束。額度用完那種擋了也只會被重試，最多 3 次。
- 不帶 `name` 的執行者底下，背景派的 `slice-check` 能不能送回執行者沒有驗過；停住檢查的理由請它先做前景能做的事，沒得做就把還沒回來的報告寫進〈交回〉。
- 它是絆線：只檢查格式，不判斷內容真假。執行者寫一個假問題就過得了，主線會把那個問題轉給使用者，看得出來。
- name 檢查只認 task-multi-run 的 brief 字樣，主線改寫 brief 時可能漏擋；要帶 name 的其他派工不受影響。
- `JILL425_STOP_CHECK=off` 可以關掉停住檢查。它原本是給 ablation 比較用的（停住檢查多出的回合會讓比較偏掉）；ablation 已在 issue #3 刪除，開關留著。e2e 不關。
- 出處：code.claude.com/docs/en/hooks.md（SubagentStop 的輸入與 `decision: block`、PreToolUse 的 `permissionDecision`）。
