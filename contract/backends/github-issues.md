# Task 後端：github-issues

task 單是 **GitHub repo 的 issue**，一律用 `gh` 存取。格式與規則見契約 `../task-contract.md`（相對本檔）；本檔只寫這個後端的機制。

指令一律在專案目錄（或它的 worktree）裡跑，單就開在 `origin` 指的那個 repo。

## 1. 單存在哪、怎麼讀

```bash
gh issue list --state open             # 列出待辦
gh issue view <n>                      # 讀一張的全文
gh issue view <n> --comments           # 連執行備註／驗收結果一起讀
```

專案有兩個以上的 remote 時（例如 fork 有 `origin` 與 `upstream`），`gh` 會優先選 `upstream`，單會開到上游去；先跑 `gh repo set-default <origin 的 owner/repo>`。

讀一張時一律帶 `--comments`：body 是現行的規劃，執行備註與驗收結果在 comment。**沒有 comment 不代表沒進度**：做到哪了看分支與 PR（§4），改了什麼看 diff。

## 2. 怎麼開新單

body 先寫進本 session 的 scratchpad 目錄再送出（長內容直接塞進 shell 會被逸出弄壞）：

```bash
gh issue create --title "<動詞開頭的標題>" --body-file <scratchpad>/issue-body.md
```

- 目標單（契約 `../ticket-kinds.md`〈目標〉）的標題前綴「目標：」，例如 `目標：讓測試保持全綠`；其他單的標題不用這個前綴。
- body 就是契約的四段，不加 frontmatter；編號由 GitHub 給，不自訂。
- 相依寫在 body 最後一行：`Depends on #<n>`（多張用逗號隔開，只記真正的前置）。沒有這一行的舊單，相依讀本文；sub-issue 與關聯只是導覽，不代表相依。

**body 是現行的規劃**：執行與驗收的產出一律追加 comment。只有 `jill425:task-plan`〈修改既有單〉改 body：`gh issue edit <n> --body-file <scratchpad>/issue-body.md`，同時追加一則 `## 規劃更新`（契約〈執行期產出〉）。這一則是驗收的對照依據（`../../docs/adr/0008-editable-issue-body.md`）。

## 3. 執行期產出寫哪

一律**追加 comment**，各自成一則、開頭標明類別（內容格式見契約）：

```bash
gh issue comment <n> --body-file <scratchpad>/result.md
```

| 類別 | 標題 |
|------|------|
| 執行備註 | `## 執行備註`（續做錨點用 `## 執行備註：續做錨點`，最新一則為準；目標單的處理紀錄用 `## 執行備註：處理紀錄`，每次一則） |
| 規劃更新 | `## 規劃更新`，每次改 body 一則 |
| 結論 | `## 結論`（調查、效能、原型單），最新一則為準 |
| 攻擊結果 | `## 攻擊結果`，每次一則 |
| 驗收結果 | `## 驗收結果` |
| 部署後確認 | `## 部署後確認`，每次一則：條件原文、跑的指令與輸出、誰跑的 |

本後端的軌跡是綁在 issue 編號上的分支、PR 與 commit，改了什麼看 diff。

哪幾條過了以驗收結果 comment 為準；body 的 checkbox 留給人自己勾。多輪重做時每輪各追加一則，最新那則為準。

## 4. 生命週期怎麼表示

**不設 status 欄位、不設狀態 label**，用 GitHub 原生語意讀：

| 契約狀態 | 怎麼看 |
|----------|--------|
| 待辦 | issue 仍 open、尚無對應分支或 PR，也沒有標「完成」的驗收結果 |
| 執行中 | 該 issue 的分支已存在（本機或遠端），還沒開 PR |
| 待測 | 已開 PR，而且還沒有驗收結果，或最新的驗收結果判定未過之後分支又有 commit（HEAD 跟它記的驗收版本不同） |
| 修正重做 | 最新的驗收結果 comment 判定未過，分支還停在它記的驗收版本——在同一條分支繼續修 |
| 完成 | 最新的驗收結果 comment 標明「完成」；PR merge 後 issue 自動 close（要等部署後確認才關的單見 §6） |
| 目標單 | 標題前綴「目標：」；open 期間都在待辦，不開分支、不派執行者，由 `jill425:task-multi-run` 處理；使用者手動 close 即完成，不需驗收結果 |
| 提案單 | issue 帶 `proposal` 標籤：別的單位提的需求，不是單。不開分支、不派執行者；先用 `jill425:proposal-review` 審，採用的部分另開單 |

**現在在做哪一張，看所在 worktree 的分支名帶的編號**（`git branch --show-current`）。

## 5. 完成是什麼動作

驗收全條通過時，驗收者追加標明「完成」的驗收結果 comment。設定自動 merge 時（見契約〈生命週期〉），checks 全綠後用 `gh pr merge <pr> --squash`；有衝突或 checks 紅燈時不 merge，記在單上並當作卡住。

**相依的前一張已完成、但 PR 還沒 merge**：新分支從前一張的分支切出，PR 的 base 設為前一張的分支（`--base <前一張的分支>`），這張單的基底也是它（`../tdd-evidence.md`〈基底〉）；前一張 merge 後，把 base 改回整合分支：`gh pr edit <pr> --base <整合分支>`。

## 6. 命名與關聯慣例

- **一張 issue 一條分支、一個 worktree、一個 PR**。開工時從最新的整合分支切出，放在專案的 `.claude/worktrees/`：
  ```bash
  git fetch origin
  git worktree add -b <n>-<slug> .claude/worktrees/<n>-<slug> origin/<整合分支>
  ```
  - 整合分支讀 git 記的預設分支：`git symbolic-ref --short refs/remotes/origin/HEAD` 印出 `origin/main` 這種形式，去掉 `origin/` 就是 `<整合分支>`。讀不到時（結束碼 128，`fatal: ref refs/remotes/origin/HEAD is not a symbolic ref`）停下問使用者，並提示可以跑 `git remote set-head origin -a` 讓 git 重新記；無人值守時這張單記為卡住。專案 `CLAUDE.md` 寫明整合分支是另一條時，以它為準。
  - 這張單之後的指令都在這個 worktree 裡跑，主目錄留給使用者。接手既有的單時 worktree 已存在就直接用；只有分支時 `git worktree add .claude/worktrees/<n>-<slug> <n>-<slug>`。
  - `.claude/worktrees/` 與 worktree 的補件（複製的 `.env`、symlink）在 `git status` 看得到時，寫進 `$(git rev-parse --git-common-dir)/info/exclude`。
- **分支上的每個 commit 開頭帶 `#<n>`**（契約〈git commit〉的格式），編號就是分支名前綴那個號。
- PR 標題比照 commit 格式（**同樣帶 `#<n>` 開頭**）；描述寫這條分支做了什麼，並連回 issue：
  ```bash
  git push -u origin <n>-<slug>
  gh pr create --base <整合分支> --title "#<n> <type>(<scope>): <subject>" --body-file <scratchpad>/pr-body.md
  ```
  PR body 最後一行寫 `Closes #<n>`；單要等部署後確認才關時（判準在契約〈生命週期〉的部署後確認）改寫 `Refs #<n>`：merge 不會關 issue。squash merge 的預設訊息取自 PR 標題，標題帶編號，整合分支上的 commit 才追得回 issue。
  **`--base` 不可省**：省略時用 repo 的預設分支，未必是實際的整合分支。開錯的補救：`gh pr edit <pr> --base <整合分支>`。
