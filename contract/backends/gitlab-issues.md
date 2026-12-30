# Task 後端：gitlab-issues

task 單是 **GitLab repo 的 issue**，一律用 `glab` 存取。格式與規則見契約 `../task-contract.md`（相對本檔）；本檔只寫這個後端的機制。

指令一律在專案目錄（或它的 worktree）裡跑，單就開在 `origin` 指的那個 repo。

## 1. 單存在哪、怎麼讀

```bash
glab issue list                    # 列出待辦
glab issue view <iid>              # 讀一張的全文
glab issue view <iid> --comments -P 100   # 連執行備註／驗收結果一起讀
```

專案有名叫 `upstream` 的 remote 時（例如 fork 有 `origin` 與 `upstream`），`glab` 會選 `upstream`，單會開到上游去；先跑 `git config remote.origin.glab-resolved base`，`glab` 就固定用 `origin`。

讀一張時一律帶 `--comments -P 100`：body 是現行的規劃，執行備註與驗收結果在 comment。`-P` 預設每頁 20 則、系統留言也算，不帶會漏掉長單後面的留言；超過 100 則用 `glab api "projects/:id/issues/<iid>/notes?per_page=100&sort=asc"` 翻頁讀完。**沒有 comment 不代表沒進度**：做到哪了看分支與 MR（§4），改了什麼看 diff。

## 2. 怎麼開新單

body 先寫進本 session 的 scratchpad 目錄再送出（長內容直接塞進 shell 會被逸出弄壞）：

```bash
glab issue create -t "<動詞開頭的標題>" --description-file <scratchpad>/issue-body.md --yes
```

- `--description-file` 才是讀檔旗標（`-F` 在 glab 是 `--output` 格式，不是 file）。
- `--yes` 免互動確認；少了它會卡在提示上。
- 相依寫在 body 最後一行：`Depends on #<iid>`（多張用逗號隔開，只記真正的前置）。沒有這一行的舊單，相依讀本文。
- 與既有 issue 相連加 `--linked-issues <iid>`：它是沒有方向的導覽連結，不代表相依。
- 目標單（契約 `../ticket-kinds.md`〈目標〉）的標題前綴「目標：」，例如 `目標：讓測試保持全綠`；其他單的標題不用這個前綴。
- body 就是契約的四段，不加 frontmatter；編號由 GitLab 給（iid），不自訂。

**body 是現行的規劃**：執行與驗收的產出一律追加 comment。只有 `jill425:task-plan`〈修改既有單〉改 body：`glab issue update <iid> --description-file <scratchpad>/issue-body.md`，同時追加一則 `## 規劃更新`（契約〈執行期產出〉）。body 改了就看不到舊版，這一則是驗收的對照依據（`../../docs/adr/0008-editable-issue-body.md`）。

## 3. 執行期產出寫哪

一律**追加 comment**，各自成一則、開頭標明類別（內容格式見契約）：

```bash
glab issue note <iid> -m "## 驗收結果
..."
```

| 類別 | 標題 |
|------|------|
| 執行備註 | `## 執行備註`（續做錨點用 `## 執行備註：續做錨點`，最新一則為準；目標單的處理紀錄用 `## 執行備註：處理紀錄`，每次一則） |
| 規劃更新 | `## 規劃更新`，每次改 body 一則 |
| 結論 | `## 結論`（調查、效能、原型單），最新一則為準 |
| 攻擊結果 | `## 攻擊結果`，每次一則 |
| 驗收結果 | `## 驗收結果` |
| 部署後確認 | `## 部署後確認`，每次一則：條件原文、跑的指令與輸出、誰跑的 |

本後端的軌跡是綁在 iid 上的分支、MR 與 commit，改了什麼看 diff。

哪幾條過了以驗收結果 comment 為準；body 的 checkbox 留給人自己勾。多輪重做時每輪各追加一則，最新那則為準。

## 4. 生命週期怎麼表示

**不設 status 欄位、不設狀態 label**，用 GitLab 原生語意讀：

| 契約狀態 | 怎麼看 |
|----------|--------|
| 待辦 | issue 仍 open、尚無對應分支或 MR，也沒有標「完成」的驗收結果 |
| 執行中 | 該 issue 的分支已存在（本機或遠端），還沒開 MR |
| 待測 | 已開 MR，而且還沒有驗收結果，或最新的驗收結果判定未過之後分支又有 commit（HEAD 跟它記的驗收版本不同） |
| 修正重做 | 最新的驗收結果 comment 判定未過，分支還停在它記的驗收版本——在同一條分支繼續修 |
| 完成 | 最新的驗收結果 comment 標明「完成」；MR merge 後 issue 自動 close（要等部署後確認才關的單見 §6） |
| 目標單 | 標題前綴「目標：」；open 期間都在待辦，不開分支、不派執行者，由 `jill425:task-multi-run` 處理；使用者手動 close 即完成，不需驗收結果 |
| 提案單 | issue 帶 `proposal` 標籤：別的單位提的需求，不是單。不開分支、不派執行者；先用 `jill425:proposal-review` 審，採用的部分另開單 |

**現在在做哪一張，看所在 worktree 的分支名帶的 iid**（`git branch --show-current`）。

## 5. 完成是什麼動作

驗收全條通過時，驗收者追加標明「完成」的驗收結果 comment。設定自動 merge 時（見契約〈生命週期〉），pipeline 全綠後照專案既有的方式 merge：看最近一個已 merge 的 MR 的 `squash`（`glab api 'projects/:id/merge_requests?state=merged&target_branch=<整合分支>&per_page=1'`），是 `true` 或還沒有前例時用 `glab mr merge <mr_iid> --squash --yes`，是 `false` 時用 `glab mr merge <mr_iid> --yes`；有衝突或 pipeline 紅燈時不 merge，記在單上並當作卡住。

**相依的前一張已完成、但 MR 還沒 merge**：新分支從前一張的分支切出，MR 目標設為前一張的分支（`-b <前一張的分支>`），這張單的基底也是它（`../tdd-evidence.md`〈基底〉）；前一張 merge 後，把目標改回整合分支：`glab mr update <mr_iid> --target-branch <整合分支>`。

## 6. 命名與關聯慣例

- **一張 issue 一條分支、一個 worktree、一個 MR**。開工時從最新的整合分支切出，放在專案的 `.claude/worktrees/`：
  ```bash
  git fetch origin
  git worktree add -b <iid>-<slug> .claude/worktrees/<iid>-<slug> origin/<整合分支>
  ```
  - 整合分支讀 git 記的預設分支：`git symbolic-ref --short refs/remotes/origin/HEAD` 印出 `origin/main` 這種形式，去掉 `origin/` 就是 `<整合分支>`。讀不到時（結束碼 128，`fatal: ref refs/remotes/origin/HEAD is not a symbolic ref`）停下問使用者，並提示可以跑 `git remote set-head origin -a` 讓 git 重新記；無人值守時這張單記為卡住。專案 `CLAUDE.md` 寫明整合分支是另一條時，以它為準。
  - 這張單之後的指令都在這個 worktree 裡跑，主目錄留給使用者。接手既有的單時 worktree 已存在就直接用；只有分支時 `git worktree add .claude/worktrees/<iid>-<slug> <iid>-<slug>`。
  - `.claude/worktrees/` 與 worktree 的補件（複製的 `.env`、symlink）在 `git status` 看得到時，寫進 `$(git rev-parse --git-common-dir)/info/exclude`。
- **分支上的每個 commit 開頭帶 `#<iid>`**（契約〈git commit〉的格式），iid 就是分支名前綴那個號：
  ```
  #21 feat(auth): add login endpoint
  ```
- MR 標題比照 commit 格式（**同樣帶 `#<iid>` 開頭**）；描述寫這條分支做了什麼，並連回 issue。單要等部署後確認才關時（判準在契約〈生命週期〉的部署後確認），把 `Closes` 換成 `Related to`：merge 不會關 issue。
  ```bash
  git push -u origin <iid>-<slug>
  glab mr create -b <整合分支> -t "#<iid> <type>(<scope>): <subject>" -d "<做了什麼>

  Closes #<iid>" --yes
  ```
  **MR 標題帶編號是 squash 後 commit 帶得到編號的唯一保證**：GitLab squash 的預設訊息取自 MR 標題，標題漏了編號，整合分支上留下的那顆 squash commit 就追不回 issue。用 merge commit 的專案靠每個 commit 的 `#<iid>` 前綴追溯。
  **`-b` 不可省**：沒帶目標分支時 `glab` 用 repo 的**預設分支**，而那未必是實際的整合分支（常見情況：預設分支是 `main`、整合分支是 `develop`）。開錯的補救：`glab mr update <mr_iid> --target-branch <整合分支>`。
