# Task 後端：gitlab-issues

task 單是 **GitLab repo 的 issue**，一律用 `glab` 存取。格式與規則見契約 `../task-contract.md`（相對本檔）；本檔只寫這個後端的機制。

**task 位置**：登記表記的 issue repo（`group/project`）。它可以跟 code 不同 repo；下文每個 `glab` 指令都帶 `-R <task 位置>`，同一個 repo 時可省。

## 1. 單存在哪、怎麼讀

```bash
glab issue list -R <task 位置>                    # 列出待辦
glab issue view <iid> -R <task 位置>              # 讀一張的全文
glab issue view <iid> -R <task 位置> --comments -P 100   # 連執行備註／驗收結果一起讀
```

讀一張時一律帶 `--comments -P 100`：body 是現行的規劃，執行備註與驗收結果在 comment。`-P` 預設每頁 20 則、系統留言也算，不帶會漏掉長單後面的留言；超過 100 則用 `glab api "projects/:id/issues/<iid>/notes?per_page=100&sort=asc"` 翻頁讀完。**沒有 comment 不代表沒進度**：做到哪了看分支與 MR（§4），改了什麼看 diff。

## 2. 怎麼開新單

body 先寫進本 session 的 scratchpad 目錄再送出（長內容直接塞進 shell 會被逸出弄壞）：

```bash
glab issue create -R <task 位置> -t "<動詞開頭的標題>" --description-file <scratchpad>/issue-body.md --yes
```

- `--description-file` 才是讀檔旗標（`-F` 在 glab 是 `--output` 格式，不是 file）。
- `--yes` 免互動確認；少了它會卡在提示上。
- 與既有 issue 相連加 `--linked-issues <iid>`。
- 目標單（契約 `../ticket-kinds.md`〈目標〉）的標題前綴「目標：」，例如 `目標：讓測試保持全綠`；其他單的標題不用這個前綴。
- body 就是契約的四段，不加 frontmatter；編號由 GitLab 給（iid），不自訂。

**body 是現行的規劃**：執行與驗收的產出一律追加 comment。只有 `jill425:task-plan`〈修改既有單〉改 body：`glab issue update <iid> -R <task 位置> --description-file <scratchpad>/issue-body.md`，同時追加一則 `## 規劃更新`（契約〈執行期產出〉）。body 改了就看不到舊版，這一則是驗收的對照依據（`../../docs/adr/0008-editable-issue-body.md`）。

## 3. 執行期產出寫哪

一律**追加 comment**，各自成一則、開頭標明類別（內容格式見契約）：

```bash
glab issue note <iid> -R <task 位置> -m "## 驗收結果
..."
```

| 類別 | 標題 |
|------|------|
| 執行備註 | `## 執行備註`（續做錨點用 `## 執行備註：續做錨點`，最新一則為準；目標單的處理紀錄用 `## 執行備註：處理紀錄`，每次一則） |
| 規劃更新 | `## 規劃更新`，每次改 body 一則 |
| 結論 | `## 結論`（調查、效能、原型單），最新一則為準 |
| 驗收結果 | `## 驗收結果` |

本後端的軌跡是綁在 iid 上的分支、MR 與 commit，改了什麼看 diff。

哪幾條過了以驗收結果 comment 為準；body 的 checkbox 留給人自己勾。多輪重做時每輪各追加一則，最新那則為準。

## 4. 生命週期怎麼表示

**不設 status 欄位、不設狀態 label**，用 GitLab 原生語意讀：

| 契約狀態 | 怎麼看 |
|----------|--------|
| 待辦 | issue 仍 open、尚無對應分支或 MR，也沒有標「完成」的驗收結果 |
| 執行中 | 已切到該 issue 的分支 |
| 待測 | 已開 MR |
| 修正重做 | 最新的驗收結果 comment 判定未過——在同一條分支繼續修 |
| 完成 | 最新的驗收結果 comment 標明「完成」；MR merge 後 issue 自動 close |
| 目標單 | 標題前綴「目標：」；open 期間都在待辦，不開分支、不派執行者，由 `jill425:task-multi-run` 處理；使用者手動 close 即完成，不需驗收結果 |

**現在在做哪一張，看當前 git 分支名帶的 iid**（`git branch --show-current`）。

## 5. 完成是什麼動作

驗收全條通過時，驗收者追加標明「完成」的驗收結果 comment。設定自動 merge 時（見契約〈生命週期〉），pipeline 全綠後照專案既有的方式 merge：看最近一個已 merge 的 MR 的 `squash`（`glab api 'projects/:id/merge_requests?state=merged&target_branch=<整合分支>&per_page=1'`），是 `true` 或還沒有前例時用 `glab mr merge <mr_iid> --squash --yes`，是 `false` 時用 `glab mr merge <mr_iid> --yes`；有衝突或 pipeline 紅燈時不 merge，記在單上並當作卡住。

**相依的前一張已完成、但 MR 還沒 merge**：新分支從前一張的分支切出，MR 目標設為前一張的分支（`-b <前一張的分支>`）；前一張 merge 後，把目標改回整合分支：`glab mr update <mr_iid> --target-branch <整合分支>`。

## 6. 命名與關聯慣例

- **一張 issue 一條分支一個 MR**：`git switch -c <iid>-<slug>`。
- **分支上的每個 commit 開頭帶 `#<iid>`**（契約〈git commit〉的格式），iid 就是分支名前綴那個號：
  ```
  #21 feat(auth): add login endpoint
  ```
- MR 標題比照 commit 格式（**同樣帶 `#<iid>` 開頭**）；描述寫這條分支做了什麼，並連回 issue（issue 在別的 repo 時寫 `Closes <group/project>#<iid>`）：
  ```bash
  git push -u origin <iid>-<slug>
  glab mr create -b <整合分支> -t "#<iid> <type>(<scope>): <subject>" -d "<做了什麼>

  Closes #<iid>" --yes
  ```
  **MR 標題帶編號是 squash 後 commit 帶得到編號的唯一保證**：GitLab squash 的預設訊息取自 MR 標題，標題漏了編號，整合分支上留下的那顆 squash commit 就追不回 issue。用 merge commit 的專案靠每個 commit 的 `#<iid>` 前綴追溯。
  **`-b` 不可省**：沒帶目標分支時 `glab` 用 repo 的**預設分支**，而那未必是實際的整合分支（常見情況：預設分支是 `main`、整合分支是 `develop`）。不確定就看既有 MR 的方向：`glab mr list --merged -P 3`。開錯的補救：`glab mr update <mr_iid> --target-branch <整合分支>`。
- 相依關係走 GitLab 的 related issues（`--linked-issues`），不自訂欄位。
