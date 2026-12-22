# skills

An opinionated Claude Code plugin (`jill425`) for disciplined agent work: every change goes through a written task, an isolated verifier, and moves on to the next task automatically. Docs and skills are written in Traditional Chinese.

一套給 Claude Code 用的工作流 plugin（plugin 名稱 `jill425`）。核心是 task 單：建單 → 執行 → 隔離驗收 → 完成，接著自動做下一張。搭配反向驗證 TDD、改動影響面分析、把一再出現的錯固化成檢查，以及架構文件、技術文章、圖表、潤稿、AI 日報等工具 skill。

## 安裝

```bash
claude plugin marketplace add jill425/skills
claude plugin install jill425@jill425
```

不需要額外的 setup，也不會改你的 git 設定。

**需要**：`git`、`bash`（macOS／Linux；Windows 請用 WSL）、`jq`。用 issue 當 task 後端時需要 `gh`（GitHub）或 `glab`（GitLab）。`verify-tdd.py`、`tasks.py` 需要 Python 3.9 以上。

## 裝了之後會改變什麼

- **不常駐任何規則**：規則都在 `contract/` 底下，各 skill 開工時只讀自己需要的那幾份。每個 session 常駐的只有各 skill 的一行 description（Claude 靠它判斷何時叫用）。
- **agent 的 commit 只收這張單的檔、訊息照格式**：`hooks/commit-check.sh` 只管登記過 task 後端的專案、只看 agent 的指令。commit 之前，`git add -A`、`git add .`、`git commit -a` 這類一次 stage 全部的寫法會被擋下，要它改用路徑指名（scratchpad 與暫存目錄不管；`JILL425_STAGE_CHECK=off` 可關掉）；commit 之後，訊息不符格式就要它 amend。你自己手動的 commit 不受影響，也不裝任何 git hook。在 `env` 設 `JILL425_COMMIT_CHECK=off` 兩個都關（設在專案的 `.claude/settings.local.json` 只影響那個專案）。
- **破壞性指令先問人**：`hooks/guard.sh` 在 agent 執行 `rm -rf`、`git push --force`、`git reset --hard`、刪分支，或用名稱帶資料庫引擎的 MCP 工具跑寫入、DDL 的 SQL 之前要求確認；`claude -p` 無人值守時這類呼叫會被拒絕，agent 照契約把單記為卡住。目標都在 scratchpad 或暫存目錄裡面的 `rm -rf` 不受影響。bypassPermissions 模式不會跳確認，直接拒絕並請你自己跑。它只比對常見的寫法，是提醒，不是安全邊界（見下面〈無人值守〉）；走 Bash 的資料庫 CLI（`psql`、`sqlcmd`）不攔。設 `JILL425_GUARD=off` 可關掉。
- **派執行者不帶 name**：`hooks/agent-name-check.sh` 擋下帶 `name` 派出 task-dev 執行者或目標單開單者的 Agent 呼叫。開著 agent teams 時，帶 name 的 subagent 會變成 teammate，它再派的審查者、攻擊者交件會失敗或送到主線（`docs/adr/0009-executor-no-name.md`）。設 `JILL425_NAME_CHECK=off` 可關掉。
- **執行者不提早結束回合**：`hooks/executor-stop-check.sh` 在 task-dev 執行者還沒用〈交回〉格式就要交件或結束回合時擋下，要它在前景等完測試、做完再交回；同一個執行者連擋 3 次後放行。其他 subagent 不受影響。設 `JILL425_STOP_CHECK=off` 可關掉。
- **本機檔案**：第一次用 task 時建立 `~/.claude/task-backends/projects.md`（每個專案的 task 放在哪）；用 `/jill425:rule-enforce` 新增全域規則時寫進 `~/.claude/enforcement.md`。兩者只存在你的機器上。

**模型分配**：依場景決定模型，不依 session：一般實作用 sonnet，困難的單（調查、效能、跨模組、重做）用 opus，收尾審查與驗收刻意用跟執行者不同的模型，攻擊與設計的兩方也用不同模型。完整對照見 `contract/dispatch.md`。想改就把 `contract/models.template.md` 複製到 `~/.claude/jill425-models.md`，只寫要改的場景。

**無人值守**（用 `claude -p` 跑 `/jill425:task-multi-run`）時要另外設三件事：

- `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`：`-p` 模式預設在主線最後一次動作後 10 分鐘就停掉背景的 subagent，而執行者做一張單常常超過 10 分鐘，會被中途砍掉。
- `JILL425_GUARD=deny`：上面那個 hook 攔到的呼叫直接拒絕，不靠「沒人回答所以被拒絕」。
- **安全邊界**：hook 只比對常見的寫法，換個寫法就繞得過，真正的限制要設在它之外：
  - 在 Claude Code 的沙箱或 devcontainer 裡跑（[sandboxing](https://code.claude.com/docs/en/sandboxing)）。
  - 不給 agent 正式環境的寫入帳號，資料庫連線用唯讀帳號。
  - 一定不准的工具寫進 `~/.claude/settings.json` 的權限規則，例如會寫資料庫的 MCP 工具；`deny` 在任何模式都擋，有人在場時想改成先問就放進 `ask`：
    ```json
    {"permissions": {"deny": ["mcp__<server>__<會寫入的工具>"]}}
    ```

**整個關掉**：`claude plugin disable jill425@jill425`。移除：`claude plugin uninstall jill425@jill425`，再視需要刪掉上面兩個本機檔案。

**建議自己加的設定**（plugin 不替你決定）：

- `~/.claude/settings.json` 設 `"attribution": {"commit": "", "pr": ""}`，讓 Claude 不在 commit 與 PR 加署名；沒設的話 commit 檢查會要 agent 拿掉。
- 契約裡有兩條在工作流之外也值得守的安全規則，想全域生效就抄進你的 `~/.claude/CLAUDE.md`：
  ```
  1. 破壞性操作先問人：rm -rf、git push --force、git reset --hard、刪分支、DB 寫入與 DDL——先說明動什麼、影響什麼，等回覆再做。（本機開發／測試用的資料庫不在此限）
  2. 正式環境只讀：要寫正式環境的資料就停下交給人；分不清是測試還是正式環境時，一律當正式環境。
  ```

## 工作流

不知道從哪開始就打 `/jill425:start`（只能手動叫用），把需求、錯誤訊息或「繼續」丟給它，它會先定模式（起新專案、修 bug、開發需求、邊做邊看、只問不開單、推進待辦、回顧），再交給那個模式的 skill；什麼都沒說時它會列出模式讓你選。每個模式的 skill 也能直接叫用。

```
/jill425:project-init ──> /jill425:task-plan ──> /jill425:task-dev（一張，你在場）
   專案 CLAUDE.md       開 task 單        切片 → 回歸與計畫對照 → 收尾審查 → task-tester 驗收
   路線圖、架構文件                       未過原地修，最多 3 輪；需要你決定時停下來問

                                        /jill425:task-multi-run（多張，可無人值守）
                                          取下一張 → 派執行者照 task-dev 做 → 完成 → 下一張
                                          沒有可做的單時彙總
```

- **兩種跑法，同一套步驟**：`/jill425:task-dev` 在你面前做一張單；`/jill425:task-multi-run` 依序把待辦派出去（相依已完成者優先、編號小的優先），每張由一個 subagent 照 `task-dev` 做，主線只選單、選模型、轉達問題與彙總，連跑一晚 context 也不會越堆越長。
- **落單前審查**：`/jill425:task-plan` 寫完草稿後，審查者同時從資料、影響、驗收三個面向對照 code（調查、效能、原型單再加「深度」：比對專家會用的原始資料、方法與外部證據；新增或改變 API、資料表、排程、畫面時再加「前例」：逐項對照 repo 裡最相近的既有同類，日期格式、型別、回應樣式、命名、頻次跟過去一致），查得到答案的缺口直接補進單，要你決定的一次問完才落單。
- **開發中就檢查**：每個 commit 後跑專案的 DoD 指令；每個切片結束，`jill425:slice-check` 在背景拿 diff 跟單比對，列出單上沒要求的 code 與還沒寫的要求。
- **檢查的份量在開單時定**：程式類的單建單時定檔次（輕、一般、重），寫在單上給你過目。輕的單（純文件、設定、低風險 bug）跳過計畫對照與 `simplify`；重的單（對外介面、schema、權限、併發）加跑影響面分析。執行者不能自己把單判成輕，執行中只能往重的方向改；隔離驗收三種都要做。
- **做事與審查分離**：送驗前的收尾審查（`code-review`、對照開發原則、找可刪的部分）交給新派的 subagent，執行者不評自己的 diff。驗收交給隔離的 `jill425:task-tester`，依單上的 `## Test 方法` 判定，用跟執行者不同的模型；沒過就由同一個執行者原地修，最多 3 輪。單上沒要求的 code 不影響判定，列出來由你決定刪或留。
- **目標單**：要讓一個狀態一直維持（測試全綠、錯誤數不超過 N）時，用 `/jill425:task-plan` 開目標單，寫明量測指令與達成條件、允許改動的路徑、開單上限。你核可一次後，`/jill425:task-multi-run` 在沒有可做的單時自己量測、從原始資料開子單並做完，直到達成、沒有改善或用完上限；每張子單照常驗收，彙總列出開了哪些。目標單本身不驗收，由你手動轉完成。
- **需要你決定就停下來問**：破壞性操作、會改變行為或資料語意的發現、驗收 3 輪仍未過。無人值守時沒有人能回答，這張單記為卡住，連同相依它與受同一個決定影響的單一起跳過。
- **決策紀錄**：選單、跳過、換方向、需要判斷的驗收結論，各記一行到 git 目錄下的 `jill425/decisions.tsv`，早上看得到每個決定的理由。跑完有卡住的單時，彙總會建議用 `/jill425:task-reflect` 回顧。
- **PR／MR 不自動 merge**：完成後照團隊流程 merge；CI 紅燈與 review 留言目前由人處理，彙總會列出待處理的 PR／MR。下一張相依於還沒 merge 的單時，疊在它的分支上做。專案 `CLAUDE.md` 寫明「完成即自動 merge」時才由 agent merge。
- **一張單一個 worktree**：issue 後端的單各自在專案的 `.claude/worktrees/<編號>-<slug>` 做，從最新的整合分支切出；主目錄留給你，你還沒 commit 的改動不會被帶進單。
- **完成之後**：會部署的單在建單時寫好退路（看到什麼訊號要退、怎麼退），專案沒有退版步驟就照實寫出來。只能在部署後驗的條件列在〈部署後確認〉，結果寫回單上才關 issue；沒過時先把單上的退路列給你決定，再開 bug 單；你說「#N 已經部署了」，agent 會代跑唯讀的那幾條。`scripts/tasks.py cleanup` 列出已關閉的單留下的鎖檔、worktree、本機分支與清掉的指令，只列不刪。
- **跟你說話用白話**：單、問你的問題、摘要、回報與彙總都先講結論、一句講一件事，術語第一次出現就解釋；檔案路徑與指令放在後面。規則在契約〈寫給人看的文字〉。
- **先讀 code**：建單、實作、驗收、解釋 code 之前，都先讀目前分支上實際的檔案，結論附 `檔案:行`；單上的描述、文件、記憶只當線索，對不上以 code 為準。
- **測試要有鑑別力**：拿掉這張單的實作，新增的測試必須紅；放回必須綠。pytest 專案用 `scripts/verify-tdd.py` 自動驗，其他測試框架照 `contract/tdd-evidence.md` 的手動步驟驗。單上要求維持不變的行為，釘它的守門測試在基底本來就會過，由驗收者指名並對到單上的一句。
- **改到介面就在真實介面上驗**：單會改變 CLI、API 或畫面時，驗收條件至少一條實際跑那個介面（專案有 `verify-<app>` 就用它），不只看單元測試。沒有這一條的單，驗收者會在缺漏裡列出。

完整規則見 `contract/task-contract.md`，以及它開頭列出的幾份分檔。

## task 放在哪

每種工作都開單，單就是這件工作的追蹤紀錄：功能、bug、調查、效能、原型、目標六種，差別只在完成長什麼樣。實作跟單上的做法不同、或做了單上沒定的選擇，都會寫在單上，日後只看單和 code 就看得懂為什麼。

| 後端 | 單存在哪 |
|---|---|
| `github-issues` | GitHub repo 的 issue，PR 以 `Closes #<n>` 連回 |
| `gitlab-issues` | GitLab repo 的 issue，MR 以 `Closes #<iid>` 連回 |
| `local-files` | 專案根目錄 `tasks/` 底下的 Markdown 檔 |

第一次在某個專案用時，agent 會問 task 放在哪個 repo（可以跟 code 不同 repo），記進登記表。

一張單長這樣：

```markdown
## 背景
登入失敗時前端只顯示「錯誤」，使用者不知道是帳號還是密碼錯。

## 目標
登入 API 依失敗原因回傳不同錯誤碼，前端顯示對應訊息。
- 範圍外：密碼重設流程

## 做法
沿用 `auth/errors.py` 的錯誤碼表；不改既有 401 的語意。

## Test 方法
- [ ] `pytest tests/test_login.py` 全綠，含帳號不存在、密碼錯誤兩個案例
- [ ] 測試有鑑別力：拿掉實作後新增的測試全紅（斷言失敗）、放回全綠（驗法見 tdd-evidence.md）
```

## Skill 一覽

| 呼叫 | 用途 |
|---|---|
| `/jill425:start` | 入口：依專案現況與你的話定模式，交給對應的 skill；沒說要做什麼時列出模式讓你選（手動觸發） |
| `/jill425:project-init` | 問答建立專案 CLAUDE.md、README、分階段路線圖、初版架構文件 |
| `/jill425:task-plan` | 釐清需求，按契約開 task 單 |
| `/jill425:debug` | 修 bug 的入口：重現、找根因、提出最小修法與完整修法，問過你才改；你選先改再落單（接 `pair-dev`）或先開單再改（接 `task-plan`） |
| `/jill425:task-dev` | 把一張單做到完成：切片開發、開發中檢查、收尾審查、派驗收、未過原地修 |
| `/jill425:pair-dev` | 邊做邊看：你一輪說一個需求，每輪看過說「可以」才 commit；收工時依這次的 commit 開單、push、開 PR／MR |
| `/jill425:task-multi-run` | 依序把待辦派出去做，轉達需要你決定的問題，完成就接下一張 |
| `/jill425:draft-review` | 計畫審查：落單前拿草稿對照 code，從資料、影響、驗收、深度、前例五個面向找缺口與要你回答的問題 |
| `/jill425:slice-check` | 計畫對照：拿單和 commit 比對，在背景跑，只回報 |
| `jill425:task-tester`（agent） | 隔離驗收，依 `## Test 方法` 判定，另列出單上沒要求的 code |
| `jill425:task-checker`（agent） | 唯讀檢查者，`draft-review` 與 `slice-check` 用它執行 |
| `/jill425:code-impact` | 改動會壞到哪：證明安全的理由，再叫用 `code-attack` 試著弄壞它 |
| `/jill425:code-attack` | 把改動弄壞：兩個不同模型的攻擊者各自在自己的 worktree 攻擊，也打它的測試；只留主線重跑得出來的發現，重現腳本另外留著，為某張單而跑時連腳本寫回單 |
| `/jill425:code-design` | 跨模組的改動先設計：從呼叫端用法推出型別與介面，兩個設計者各拿一個不同的設計約束畫方案，逐列對照設計警訊選一個再實作 |
| `/jill425:code-how` | 這段 code 怎麼運作：元件、流程、東西在哪、坑；範圍大時派探索者分頭查再整合 |
| `/jill425:code-why` | 這段 code 為什麼長這樣：查 git、PR／MR、issue 與接上的文件、聊天、錯誤追蹤，每個結論標證據強度 |
| `/jill425:task-reflect` | 回顧一輪：從單上紀錄、決策紀錄、對話找經驗，提出 skill、契約、專案規則的修改，你同意才改 |
| `/jill425:rule-enforce` | 同類錯第二次出現就改成會自動擋的檢查，維護對照表 |
| `/jill425:project-verify` | 產生專案內的 `verify-<app>` skill：啟動、操作、留證據、清理（手動觸發） |
| `/jill425:doc-arch` | 結構化 Markdown 架構文件（`docs/arch/`） |
| `/jill425:doc-article` | 把對話整理成技術文章，寫進 Notion（手動觸發） |
| `/jill425:diagram-mermaid` | 深色技術風 Mermaid 圖（手動觸發） |
| `/jill425:text-polish` | 依對象與頻道潤稿 |
| `/jill425:digest-ai` | 每日 AI 技術日報，寫進 Notion（手動觸發） |

Notion 相關 skill 需要接上 Notion MCP；資料庫以名稱搜尋，找不到時會先問要寫到哪。

## 目錄

| 路徑 | 內容 |
|---|---|
| `contract/task-contract.md` | 主檔：invariants、單的格式、Test 方法、執行期產出、生命週期、決策紀錄、commit 格式、後端 |
| `contract/dispatch.md` | 派 subagent 的慣例與模型分配 |
| `contract/principles.md` | 開發原則 |
| `contract/ticket-kinds.md` | bug、調查、效能、原型、目標單的額外規定 |
| `contract/tdd-evidence.md` | 驗「測試有鑑別力」的方法 |
| `contract/backends/` | task 後端 adapter（GitHub、GitLab、本機檔）、登記表範本、新增後端的說明 |
| `contract/enforcement.md` | 規則 ↔ 強制方式對照表 |
| `contract/models.template.md` | 模型分配的本機設定範本 |
| `scripts/verify-tdd.py` | 反向驗證（pytest） |
| `scripts/log-decision.sh` | 決策紀錄：無人值守時每個重要決定記一行 |
| `scripts/find-backend.sh` | 認後端：在本機登記表找目前 repo 那一列 |
| `scripts/task-lock.sh` | 單的鎖檔：避免兩個 session 同時做同一張單 |
| `scripts/tasks.py` | 每張單現在的狀態（`list`）、已關閉的單可以清的東西（`cleanup`，只列不刪）、清決策紀錄（`prune-decisions`）；支援 local-files 與 gitlab-issues |
| `hooks/` | agent 的 stage 與 commit 格式檢查、破壞性指令先問人、派執行者不帶 name（`agent-name-check.sh`）、執行者不提早結束回合（`executor-stop-check.sh`） |
| `GLOSSARY.md`、`docs/adr/`、`CLAUDE.md` | 用詞、設計決定、維護這個 repo 的規則 |
| `skills/`、`agents/` | 各 skill 與 tester、checker 兩個 agent |
| `tests/e2e/` | 端到端測試；改了 skill、agent 或契約之後跑一次 |
| `tests/ablation/` | 拿掉一項（例如 `principles.md`）再跑端到端場地，用數字與盲測審查跟沒拿掉的比 |
| `tests/hooks/` | `hooks/` 與 `scripts/` 各支的回歸案例；改了它們之後跑 |

## 搭配

Excalidraw 圖表推薦 [coleam00/excalidraw-diagram-skill](https://github.com/coleam00/excalidraw-diagram-skill)，請直接從上游安裝。

## English

`jill425` is a Claude Code plugin for running agent work through written tasks. All skills, contracts, and hook messages are in Traditional Chinese; the agent reads them fine, but you will need to read Chinese (or a translator) to review tickets and reports.

**Install**

```bash
claude plugin marketplace add jill425/skills
claude plugin install jill425@jill425
```

Requires `git`, `bash` (macOS/Linux; WSL on Windows), and `jq`. Issue backends need `gh` (GitHub) or `glab` (GitLab). `verify-tdd.py` and `tasks.py` need Python 3.9+.

**What it changes**

- No rules are injected into every session. Rules live under `contract/`, and each skill reads only the files it needs when it starts; only each skill's one-line description stays loaded so Claude knows when to invoke it.
- In projects registered with a task backend, keeps the agent's commits to the ticket's own files and in the contract's format (`hooks/commit-check.sh`): staging everything at once (`git add -A`, `git add .`, `git commit -a`) is denied with a hint to stage by path, and a commit whose message doesn't match is sent back for an amend. Scratchpad and temp directories are exempt from the staging check (`JILL425_STAGE_CHECK=off` turns it off). Your manual commits and git config are untouched. Opt out of both with `JILL425_COMMIT_CHECK=off` in a settings `env` block.
- Asks before the agent runs `rm -rf`, `git push --force`, `git reset --hard`, deletes a branch, or sends a SQL write or DDL statement through an MCP tool named after a database engine (`hooks/guard.sh`). In unattended `claude -p` runs these calls are denied and the ticket is marked stuck. In `bypassPermissions` mode there is no prompt either: the call is denied and the agent is told to ask you to run it yourself. `rm -rf` under the scratchpad or temp directories is allowed. It matches common spellings only: it is a tripwire, not a security boundary, and database CLIs run through Bash (`psql`, `sqlcmd`) are not covered. Opt out with `JILL425_GUARD=off`.
- Blocks an Agent call that dispatches a task-dev implementer or a goal-ticket opener with a `name` (`hooks/agent-name-check.sh`). With agent teams on, a named subagent becomes a teammate, and the reviewers and attackers it dispatches fail to hand back or report to the main thread instead (`docs/adr/0009-executor-no-name.md`). Opt out with `JILL425_NAME_CHECK=off`.
- Stops a task-dev implementer from handing back or ending its turn without its hand-back report (`hooks/executor-stop-check.sh`): it is told to wait for tests in the foreground and finish first, and is let go after 3 blocks in a row. Other subagents are unaffected. Opt out with `JILL425_STOP_CHECK=off`.
- Keeps two local files: `~/.claude/task-backends/projects.md` (where each project's tasks live) and, if you use `/jill425:rule-enforce`, `~/.claude/enforcement.md`.
- Models are chosen per scenario, not per session: sonnet for routine implementation, opus for hard tickets (investigation, performance, cross-module, retries), and the closing reviewer and the verifier always use a different model from the implementer. See the contract's model allocation table. Override per role in `~/.claude/jill425-models.md` (template: `contract/models.template.md`).
- For unattended runs with `claude -p`, set `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`; otherwise `-p` stops background subagents 10 minutes after the main thread's last action, and implementing a ticket often takes longer. Also set `JILL425_GUARD=deny` so the hook refuses outright instead of asking, and put the real boundary outside the hook: run in Claude Code's sandbox or a devcontainer, give the agent no production write credentials, and add `deny` permission rules in `~/.claude/settings.json` for tools that must never run (for example an MCP tool that writes to a database).
- Disable everything with `claude plugin disable jill425@jill425`.
- Two safety rules in the contract (ask before destructive operations; production is read-only) are worth having globally. Copy them into your own `~/.claude/CLAUDE.md` if you want that; the plugin does not do it for you.

**Workflow**

Start with `/jill425:start` (manual only): give it a request, a bug report, or "continue". It picks a mode (new project, fix a bug, build a feature, pair, ask without a ticket, work the backlog, reflect) and hands off to that mode's skill; with nothing to go on, it lists the modes and asks. Each mode's skill can also be called directly. `/jill425:debug` reproduces a bug, finds the root cause, proposes a minimal and a full fix, and asks before changing anything: you choose to fix first and write the ticket after (`/jill425:pair-dev`) or write the ticket first (`/jill425:task-plan`). `/jill425:code-attack` sends two attackers on different models to break a diff, a branch, or a ticket's change, each in its own worktree; only findings the main thread can rerun are kept, and when run for a ticket they are written back to it with the reproduction script.

1. `/jill425:project-init` sets up the project's `CLAUDE.md`, README, roadmap, and an architecture doc.
2. `/jill425:task-plan` writes tickets with four sections: background, goal, approach, and objective test criteria.
3. `/jill425:task-dev` takes one ticket to done in front of you: it works in slices, runs the project's checks after each commit, compares each slice against the ticket in the background (`jill425:slice-check`), then sends a fresh `jill425:task-tester` to verify. A failed verification is fixed in place, up to 3 rounds, and when a decision is yours to make it stops and asks. `/jill425:task-multi-run` works through the backlog by dispatching one subagent per ticket that follows the same `task-dev` steps; the main thread only picks, chooses the model, relays questions, and summarizes. In unattended runs a ticket that needs a decision is marked stuck and skipped along with the tickets it affects. `/jill425:pair-dev` (manual only) turns this around for hands-on work: you give one request per round and check each result yourself, a round is committed only after you say it is fine, and the ticket is written from those commits at the end, then pushed with a PR/MR.
4. A goal ticket keeps a measurable state true (tests green, error count under N): it names a measurement command, a success condition, the paths changes may touch, and caps on how many tickets may be opened. Once you approve it, `/jill425:task-multi-run` measures it when the backlog is empty, opens and completes sub-tickets on its own until the goal is met, stops improving, or hits a cap, and lists what it opened in the summary. Each sub-ticket is verified as usual; you close the goal ticket yourself.
5. Each notable decision (picking, skipping, changing course, judgment calls in verification) is logged to `jill425/decisions.tsv` in the git directory. `/jill425:task-reflect` reviews a run and proposes skill or rule edits, applied only with your approval.
6. PRs/MRs are not merged automatically unless the project's `CLAUDE.md` says so; CI failures and review comments are left to you. A ticket that depends on an unmerged one is stacked on its branch.
7. Each code ticket gets a tier when it is written (light, normal, heavy), recorded on the ticket for you to approve. A light ticket (docs, config, a low-risk bug) skips the per-slice plan comparison and `simplify`; a heavy one (public interface, schema, auth, concurrency) adds the blast-radius analysis. The implementer may not downgrade a ticket, only upgrade it, and every tier is still verified by the isolated tester. A ticket whose change will be deployed also states how to back out: which signal means roll back, and how.
8. With an issue backend, each ticket gets its own worktree under `.claude/worktrees/`, cut from the latest integration branch, so your uncommitted changes in the main checkout never end up in a ticket. Criteria that can only be checked after deployment are listed on the ticket, and the issue stays open until their results are written back. `scripts/tasks.py` lists every ticket's current state and, for closed tickets, the leftover locks, worktrees and local branches with the command to remove each; it never deletes anything itself.

Every piece of work gets a ticket (feature, bug, investigation, performance, prototype, or goal), and the ticket is the tracking record: deviations from the planned approach and design choices are written on it, so the ticket and the code never silently diverge.

Tasks can live in GitHub issues, GitLab issues (possibly in a different repo from the code), or Markdown files under `tasks/`. The first time you use a project, the agent asks where its tasks live.

**Plain wording**: tickets, questions, summaries and reports addressed to you lead with the conclusion, say one thing per sentence, explain a term the first time it appears, and put file paths and commands after the plain sentence.

**Read the code first**: every role reads the actual files on the current branch before explaining, changing, or judging code, and cites `file:line`. Ticket descriptions, docs, and memory are hints that may be stale.

**Tests must discriminate**: with the ticket's implementation removed, every new test must fail; with it restored, every test must pass. `scripts/verify-tdd.py` checks this automatically for pytest projects; other frameworks follow a manual procedure in `contract/tdd-evidence.md`.

**Verify on the real surface**: when a ticket changes a CLI, an API, or a screen, at least one test criterion runs that surface for real (through the project's `verify-<app>` skill when it exists), not only unit tests. The verifier flags tickets that lack one.

## 授權

MIT，見 `LICENSE`。部分 skill 改寫自 [pstack](https://github.com/cursor/plugins/tree/main/pstack)（MIT）與 [mattpocock/skills](https://github.com/mattpocock/skills)（MIT），來源與原授權見 `THIRD_PARTY_NOTICES.md`。
