# skills

`jill425` 是 Claude Code 的工作流 plugin。
它用 task 單管理每一件工作：建單、執行、隔離驗收、完成。
一張單完成後，它可以接著做下一張。

## 安裝

```bash
claude plugin marketplace add jill425/skills
claude plugin install jill425@jill425
```

安裝後不需要其他設定。
plugin 不改你的 git 設定。

**需要的工具**

| 工具 | 什麼時候需要 |
|---|---|
| `git`、`bash`、`jq` | 一律需要。Windows 請用 WSL。 |
| `gh` | 單放在 GitHub issue 時 |
| `glab` | 單放在 GitLab issue 時 |
| Python 3.9 以上 | 執行 `scripts/verify-tdd.py` 或 `scripts/tasks.py` 時 |

## 裝了之後會改變什麼

plugin 不在每個 session 常駐規則。
規則放在 `contract/`。
每個 skill 開工時只讀它需要的檔。
每個 session 常駐的只有各 skill 的一行說明。

plugin 裝了 4 個自動檢查。
每個檢查是一個 hook。
hook 是 Claude Code 在 agent 使用工具前後自動執行的腳本。

| 檢查 | 做什麼 | 關閉的設定 |
|---|---|---|
| commit 檢查 | 管 agent 怎麼 stage、commit 訊息怎麼寫 | `JILL425_COMMIT_CHECK=off` |
| 破壞性指令先問人 | agent 執行破壞性指令前先問你 | `JILL425_GUARD=off` |
| 派執行者不帶 name | 擋下帶 `name` 派出的執行者 | `JILL425_NAME_CHECK=off` |
| 執行者不提早結束回合 | 擋下還沒交回就結束的執行者 | `JILL425_STOP_CHECK=off` |

把設定寫在 `settings.json` 的 `env`。
寫在專案的 `.claude/settings.local.json` 時，只影響那個專案。

### commit 檢查

腳本是 `hooks/commit-check.sh`。
這個檢查只管 agent 的 commit。
你手動的 commit 不受影響。
plugin 不安裝 git hook。

**適用的專案**：主目錄的 `CLAUDE.md` 有 `## Task 單` 一節的專案。見〈task 放在哪〉。

| 時機 | 檢查什麼 | 不符合時 |
|---|---|---|
| commit 之前 | agent 是否一次 stage 全部檔案 | 擋下。agent 改用路徑指名。 |
| commit 之後 | commit 訊息是否符合契約的格式 | 要求 agent 修改訊息。 |

一次 stage 全部檔案的寫法有四種：`git add -A`、`git add .`、`git add -u`、`git commit -a`。

**例外**：工作目錄在 scratchpad 或暫存目錄時，不檢查 stage。

**關閉**

| 設定 | 效果 |
|---|---|
| `JILL425_STAGE_CHECK=off` | 關閉 commit 之前的檢查 |
| `JILL425_COMMIT_CHECK=off` | 兩個檢查都關閉 |

### 破壞性指令先問人

腳本是 `hooks/guard.sh`。
agent 執行下列指令前，Claude Code 先問你。

- `rm -rf`
- `git push --force`
- `git reset --hard`
- 刪除分支
- 寫入資料或 DDL 的 SQL，而且工具是名稱帶資料庫引擎的 MCP 工具

| 情況 | 結果 |
|---|---|
| 你在場 | 跳出確認。 |
| `claude -p` 無人值守 | 拒絕。agent 把單記為卡住。 |
| bypassPermissions 模式 | 拒絕。agent 請你自己執行。 |
| `rm -rf` 的目標都在 scratchpad 或暫存目錄 | 放行。 |

**限制**

- 這個檢查是絆線，不是安全邊界。它只比對常見的寫法。
- 它不檢查經 Bash 執行的資料庫 CLI，例如 `psql`、`sqlcmd`。
- 安全邊界的設定見〈無人值守〉。

**設定**

| 設定 | 效果 |
|---|---|
| `JILL425_GUARD=off` | 關閉這個檢查 |
| `JILL425_GUARD=deny` | 一律拒絕，不問人 |

### 派執行者不帶 name

腳本是 `hooks/agent-name-check.sh`。
它擋下帶 `name` 的 Agent 呼叫。

**適用**：派出 task-dev 執行者，或派出目標單的開單者。

**原因**：開著 agent teams 時，帶 `name` 的 subagent 會變成 teammate。
它再派出的審查者與攻擊者，交件會失敗或送到主線。
細節見 `docs/adr/0009-executor-no-name.md`。

**關閉**：`JILL425_NAME_CHECK=off`。

### 執行者不提早結束回合

腳本是 `hooks/executor-stop-check.sh`。

**適用**：task-dev 執行者。其他 subagent 不受影響。

1. 執行者還沒用〈交回〉格式回報，就要交件或結束回合。
2. 檢查擋下它。
3. 執行者在前景等測試跑完，把工作做完，再交回。

同一個執行者連續被擋 3 次後，檢查放行。

**關閉**：`JILL425_STOP_CHECK=off`。

### 本機檔案

下列兩個檔只存在你的機器上。

| 檔案 | 什麼時候出現 |
|---|---|
| `~/.claude/enforcement.md` | 你用 `/jill425:rule-enforce` 新增全域規則時 |
| `~/.claude/jill425-models.md` | 你自己建立它來改模型分配時 |

每個專案的單放在哪，寫在專案自己的 `CLAUDE.md`，不放本機。

### 模型分配

plugin 依場景選模型，不依 session 的模型。

| 場景 | 模型 |
|---|---|
| 一般的實作 | sonnet |
| 困難的單：調查、效能、跨模組、重做 | opus |
| 收尾審查、驗收 | 跟執行者不同的模型 |
| 攻擊的兩方、設計的兩方 | 兩方用不同的模型 |

完整的對照見 `contract/dispatch.md`。

**修改模型分配**

1. 複製 `contract/models.template.md` 到 `~/.claude/jill425-models.md`。
2. 只寫要改的場景。

### 無人值守

用 `claude -p` 執行 `/jill425:task-multi-run` 時，做下列三項設定。

1. 設定 `CLAUDE_CODE_PRINT_BG_WAIT_CEILING_MS=0`。
   - `-p` 模式在主線最後一次動作後 10 分鐘，會停掉背景的 subagent。
   - 執行者做一張單常超過 10 分鐘。
2. 設定 `JILL425_GUARD=deny`。
   - 破壞性指令的檢查會直接拒絕，不等人回答。
3. 在 hook 之外設定安全邊界。
   - hook 只比對常見的寫法。換個寫法就繞得過。

**安全邊界的做法**

- 在 Claude Code 的沙箱或 devcontainer 裡執行。見 [sandboxing](https://code.claude.com/docs/en/sandboxing)。
- 不給 agent 正式環境的寫入帳號。資料庫連線用唯讀帳號。
- 把一定不准用的工具寫進 `~/.claude/settings.json` 的 `deny` 規則：
  ```json
  {"permissions": {"deny": ["mcp__<server>__<會寫入的工具>"]}}
  ```
  `deny` 在任何模式都會擋。有人在場時想改成先問，就放進 `ask`。

### 關閉與移除

| 目的 | 指令 |
|---|---|
| 關閉整個 plugin | `claude plugin disable jill425@jill425` |
| 移除 plugin | `claude plugin uninstall jill425@jill425` |

移除後，視需要刪除〈本機檔案〉列的檔。

### 建議自己加的設定

plugin 不替你做下列兩項設定。

1. 在 `~/.claude/settings.json` 設定 `"attribution": {"commit": "", "pr": ""}`。
   - Claude 就不在 commit 與 PR 加署名。
   - 沒設定時，commit 檢查會要求 agent 拿掉署名。
2. 把下列兩條安全規則抄進你的 `~/.claude/CLAUDE.md`，它們就全域生效。
   ```
   1. 破壞性操作先問人：rm -rf、git push --force、git reset --hard、刪分支、DB 寫入與 DDL——先說明動什麼、影響什麼，等回覆再做。（本機開發／測試用的資料庫不在此限）
   2. 正式環境只讀：要寫正式環境的資料就停下交給人；分不清是測試還是正式環境時，一律當正式環境。
   ```

## 工作流

### 開始

1. 輸入 `/jill425:task-start`。這個 skill 只能手動叫用。
2. 給它需求、錯誤訊息，或說「繼續」。
3. 它選一個模式，再交給那個模式的 skill。

你沒有說要做什麼時，它列出模式讓你選。
每個模式的 skill 也可以直接叫用。

| 模式 | 做什麼 | 會不會開單 |
|---|---|---|
| 起新專案 | 建立專案規則與路線圖 | 不會 |
| 修 bug | 先重現、找根因，問過你才改 | 你選：先改再開單，或先開單再改 |
| 開發需求 | 開單、做、隔離驗收 | 會，先開 |
| 邊做邊看 | 一輪一個需求，你每輪看過才 commit | 收工才開 |
| 只問不開單 | 解釋、查原因、看影響面、攻擊改動、先設計介面 | 不會 |
| 推進待辦 | 做既有的單、部署後確認 | 用既有的單 |
| 回顧 | 整理經驗、把重複的錯做成檢查 | 不會 |

### 主要的流程

| 順序 | skill | 做什麼 |
|---|---|---|
| 1 | `/jill425:project-init` | 建立專案的 `CLAUDE.md`、README、路線圖、架構文件 |
| 2 | `/jill425:task-plan` | 開 task 單 |
| 3 | `/jill425:task-dev` | 做一張單。你在場。 |
| 3 | `/jill425:task-multi-run` | 依序做多張單。可以無人值守。 |

`/jill425:task-dev` 做一張單的步驟：

1. 把單切成切片。切片是做完就能跑起來看到結果的一小步。
2. 每個 commit 後執行專案的 DoD 指令。
3. 每個切片結束時做計畫對照。
4. 送驗前做收尾審查。
5. 派 `jill425:task-tester` 驗收。
6. 驗收沒過時原地修。最多 3 輪。

`/jill425:task-multi-run` 做多張單的步驟：

1. 選下一張單。相依都已完成的單優先，其次是編號小的單。
2. 派一個 subagent 當執行者。它照 `task-dev` 的步驟做。
3. 完成後選下一張。
4. 沒有可做的單時，彙總結果。

主線只做四件事：選單、選模型、轉達問題、彙總。
所以連續跑一晚，主線的 context 不會越堆越長。

### 建單

`/jill425:task-plan` 寫完草稿後，審查者對照 code 審查草稿。

| 面向 | 什麼時候審 |
|---|---|
| 影響、驗收 | 每張單 |
| 資料 | 單碰到資料表、migration 或種子檔時 |
| 前例 | 單新增或改變對外形狀時 |
| 深度 | 調查、效能、原型單 |

- 前例：對照 repo 裡最相近的既有同類。對照日期格式、型別、回應樣式、命名、頻次。
- 深度：對照專家會用的原始資料、方法與外部證據。
- 查得到答案的缺口，審查後直接補進單。
- 要你決定的事，一次問完才落單。

### 檔次

程式類的單在建單時定檔次。
檔次寫在單上，讓你過目。
檔次決定驗收以外要做哪些檢查。

| 檔次 | 例子 | 計畫對照、`simplify` | 影響面分析 | 隔離驗收 |
|---|---|---|---|---|
| 輕 | 純文件、設定、低風險 bug | 跳過 | 不做 | 做 |
| 一般 | 其餘 | 做 | 不做 | 做 |
| 重 | 對外介面、schema、權限、併發 | 做 | 做 | 做 |

- 執行者不能自己把單判成輕。
- 執行中只能把檔次往重的方向改。

### 檢查與驗收

- **開發中**：`jill425:slice-check` 在背景拿 diff 跟單比對。它列出單上沒要求的 code，以及還沒寫的要求。
- **收尾審查**：由新派的 subagent 做。執行者不評自己的 diff。
- **驗收**：由隔離的 `jill425:task-tester` 做。它只依單上的 `## Test 方法` 判定。
- **模型**：驗收者用跟執行者不同的模型。
- **沒過時**：同一個執行者原地修。最多 3 輪。
- **單上沒要求的 code**：不影響判定。驗收者列出來，由你決定刪或留。

### 測試的要求

- **測試有鑑別力**：拿掉這張單的實作，新增的測試必須失敗。放回實作，測試必須通過。
- pytest 專案用 `scripts/verify-tdd.py` 自動驗。
- 其他測試框架照 `contract/tdd-evidence.md` 的手動步驟驗。
- **守門測試**：它釘住單上要求維持不變的行為，在基底本來就會通過。驗收者指名它，並對到單上的一句。
- **在真實介面上驗**：適用於改變 CLI、API 或畫面的單。至少一條驗收條件要實際執行那個介面。
- 專案有 `verify-<app>` skill 時，用它驗。
- 單缺少這一條時，驗收者會列在缺漏裡。

### 目標單

目標單讓一個量得到的狀態一直維持。
例子：測試全綠、錯誤數不超過 N。

1. 用 `/jill425:task-plan` 開目標單。
2. 在單上寫明：量測指令、達成條件、允許改動的路徑、開單上限。
3. 你核可一次。
4. 沒有可做的單時，`/jill425:task-multi-run` 自己量測。
5. 它從原始資料開子單，並把子單做完。
6. 它在下列情況停止：達成、沒有改善、用完上限。

每張子單照常驗收。
彙總會列出開了哪些子單。
目標單本身不驗收。由你手動把它轉為完成。

### 需要你決定時

agent 在下列情況停下來問你。

- 破壞性操作
- 會改變行為或資料語意的發現
- 驗收 3 輪仍未通過

無人值守時沒有人能回答。
agent 把這張單記為卡住。
它跳過這張單、相依它的單，以及受同一個決定影響的單。

### 紀錄

- **決策紀錄**：agent 把流程上的決定各記一行到 git 目錄下的 `jill425/decisions.tsv`。
- 記錄的決定有四種：選單、跳過、換方向、需要判斷的驗收結論。
- **單上的紀錄**：實作跟單上的做法不同時，agent 寫在單上。
- **回顧**：有卡住的單時，彙總會建議你用 `/jill425:task-reflect` 回顧。

### 分支、worktree 與 merge

- **一張單一個 worktree**：issue 後端的單在 `.claude/worktrees/<編號>-<slug>` 做。
- worktree 從最新的整合分支切出。
- 主目錄留給你。你還沒 commit 的改動不會被帶進單。
- **merge**：agent 不自動 merge PR／MR。你照團隊的流程 merge。
- 專案的 `CLAUDE.md` 寫明「完成即自動 merge」時，agent 才 merge。
- CI 紅燈與 review 留言由你處理。彙總會列出待處理的 PR／MR。
- 下一張單相依於還沒 merge 的單時，agent 疊在那張單的分支上做。

### 部署之後

- **退路**：會部署的單在建單時寫好退路。退路是：看到什麼訊號要退、怎麼退。
- 專案沒有退版步驟時，單上照實寫出來。
- **部署後確認**：只能在部署後驗的條件，列在〈部署後確認〉。
- 結果寫回單上之後，issue 才關閉。
- 你說「#N 已經部署了」，agent 就代跑其中唯讀的條件。
- 條件沒過時，agent 先把單上的退路列給你決定，再開 bug 單。
- **清理**：`scripts/tasks.py cleanup` 列出已關閉的單留下的東西，以及清掉的指令。它只列不刪。
- 留下的東西有三種：鎖檔、worktree、本機分支。

### 共同的規則

- **用白話回報**：先講結論。一句講一件事。術語第一次出現就解釋。檔案路徑與指令放在後面。
- 這條規則適用於單、問你的問題、摘要、回報與彙總。規則在契約〈寫給人看的文字〉。
- **先讀 code**：agent 先讀目前分支上的檔案，才建單、實作、驗收或解釋 code。
- 結論附 `檔案:行`。
- 單上的描述、文件、記憶只當線索。它們跟 code 對不上時，以 code 為準。

完整的規則見 `contract/task-contract.md`，以及它開頭列出的分檔。

## task 放在哪

每一種工作都開單。
單是這件工作的追蹤紀錄。
單有六種：功能、bug、調查、效能、原型、目標。

| 後端 | 單存在哪 |
|---|---|
| `github-issues` | GitHub repo 的 issue。PR 用 `Closes #<n>` 連回。 |
| `gitlab-issues` | GitLab repo 的 issue。MR 用 `Closes #<iid>` 連回。 |
| `local-files` | 專案根目錄 `tasks/` 底下的 Markdown 檔 |

issue 開在專案自己的 repo。

**宣告後端**

在專案的 `CLAUDE.md` 加下列一節。
標題與欄名是固定的。
值從上表的三個後端選一個。

```markdown
## Task 單

- 後端：`github-issues`
```

- agent 讀主目錄的 `CLAUDE.md`。在 worktree 裡執行時也一樣。
- 把這一節 commit 進預設分支。

**專案沒有這一節時**

- agent 第一次使用時問你單放在哪，補上這一節再開工。
- 補上之前，commit 檢查不管這個專案，也不會提示。

**一張單的樣子**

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
| `/jill425:task-start` | 入口。依專案現況與你的話選模式。只能手動叫用。 |
| `/jill425:project-init` | 用問答建立專案的 `CLAUDE.md`、README、路線圖、架構文件 |
| `/jill425:task-plan` | 釐清需求，照契約開 task 單 |
| `/jill425:code-debug` | 修 bug 的入口。重現、找根因、提出修法，問過你才改。 |
| `/jill425:task-dev` | 把一張單做到完成 |
| `/jill425:task-pair` | 邊做邊看。你每輪看過說「可以」才 commit，收工時才開單。 |
| `/jill425:task-multi-run` | 依序把待辦的單派出去做 |
| `/jill425:slice-check` | 計畫對照。拿單和 commit 比對，只回報。 |
| `jill425:task-tester`（agent） | 隔離驗收。依 `## Test 方法` 判定。 |
| `jill425:task-checker`（agent） | 唯讀檢查者。計畫審查與計畫對照由它執行。 |
| `/jill425:code-impact` | 改動會壞到哪。先證明安全的理由，再叫用 `code-attack`。 |
| `/jill425:code-attack` | 把改動弄壞。兩個不同模型的攻擊者各自攻擊，也攻擊它的測試。 |
| `/jill425:code-design` | 跨模組的改動先設計介面。兩個設計者各提一個方案。 |
| `/jill425:code-how` | 解釋一段 code 怎麼運作 |
| `/jill425:code-why` | 查一段 code 為什麼長這樣 |
| `/jill425:task-reflect` | 回顧一輪。提出 skill、契約、專案規則的修改，你同意才改。 |
| `/jill425:rule-enforce` | 同一種錯第二次出現時，改成會自動擋的檢查 |
| `/jill425:project-verify` | 替專案產生 `verify-<app>` skill。只能手動叫用。 |
| `/jill425:doc-arch` | 寫或更新專案的架構文件（放在專案的 `docs/arch/`） |
| `/jill425:text-polish` | 依對象與頻道潤稿 |

## 目錄

| 路徑 | 內容 |
|---|---|
| `contract/task-contract.md` | 契約的主檔：單的格式、Test 方法、生命週期、commit 格式、後端 |
| `contract/dispatch.md` | 派 subagent 的慣例與模型分配 |
| `contract/principles.md` | 開發原則 |
| `contract/ticket-kinds.md` | bug、調查、效能、原型、目標單的額外規定 |
| `contract/tdd-evidence.md` | 驗「測試有鑑別力」的方法 |
| `contract/backends/` | 每種後端的 adapter，以及新增後端的說明 |
| `contract/enforcement.md` | 每條規則由誰自動擋的對照表 |
| `contract/models.template.md` | 模型分配的本機設定範本 |
| `scripts/verify-tdd.py` | 反向驗證（pytest） |
| `scripts/log-decision.sh` | 寫一行決策紀錄 |
| `scripts/task-lock.sh` | 單的鎖檔。避免兩個 session 同時做同一張單。 |
| `scripts/tasks.py` | 列出每張單的狀態（`list`）、可以清的東西（`cleanup`）、清決策紀錄（`prune-decisions`）。支援 `local-files` 與 `gitlab-issues`。 |
| `hooks/commit-check.sh` | commit 檢查 |
| `hooks/guard.sh` | 破壞性指令先問人 |
| `hooks/agent-name-check.sh` | 派執行者不帶 name |
| `hooks/executor-stop-check.sh` | 執行者不提早結束回合 |
| `GLOSSARY.md` | 用詞 |
| `docs/adr/` | 設計決定的紀錄 |
| `CLAUDE.md` | 維護這個 repo 的規則 |
| `skills/`、`agents/` | 各 skill，以及 tester、checker 兩個 agent |
| `tests/e2e/` | 端到端測試。改了 skill、agent 或契約之後執行。 |
| `tests/hooks/` | `hooks/` 與 `scripts/` 的回歸測試。改了它們之後執行。 |

## 授權

MIT，見 `LICENSE`。
第三方內容的授權聲明見 `THIRD_PARTY_NOTICES.md`。
