---
id: 1
title: 新增目標單，讓 task-multi-run 在核可範圍內自己開單做到目標達成
status: Verified
dependencies: []
---

## 背景

目前每張單都要使用者在 `jill425:task-plan` 步驟 6 明確同意才落單（`skills/task-plan/SKILL.md` 步驟 6）；`jill425:task-multi-run` 只做已經開好的單，步驟 1 找不到可做的單就直接彙總（`skills/task-multi-run/SKILL.md` 步驟 1「沒有可做的單 → 走步驟 5」）。使用者只能一張一張交代工作。

依據是 Felix Rieseberg〈How to be more ambitious: A tutorial for humans with models〉（2026-10-13）的 Altitude：交出結果，不交出單件任務。他從「修這幾個 crash」改成「讓 app 保持沒有 crash」，前提是先讓 crash 資料拿得到，也能重現與驗證修正。

這次對話已定案的決策：
- 目標記在新的單種類「目標單」，跟其他單放在同一個後端，由 `jill425:task-plan` 建立，使用者核可一次（照步驟 6）。
- 「目標達成沒」由一條**量測指令**決定：測試、lint、CI 腳本、統計 log 錯誤數的指令都可以，輸出對照單上寫的達成條件。
- 在核可的範圍內，agent 從原始資料自己開子單：照 `task-plan` 步驟 1–5 開（含審查者），不等人同意就落單並執行；有開單上限，彙總列出開了哪些。審查留下要人回答的問題時，當作需要人決定：那張子單不落單，停下。
- 超出範圍、或碰到契約 invariant 4、5（破壞性操作、正式環境）的，照現有規則停下。
- 本 repo 的 task 後端登記為 local-files（2026-11-16）。

審查時查到的現況（`file:line` 以 `feat/outside-review` 分支為準）：
- 單沒有種類欄位：local-files 的 frontmatter 只有 id、title、status、dependencies（`contract/backends/local-files.md:32-37`），可以開始的條件只看 status 與 dependencies（`local-files.md:83`）；issue 後端明寫不設 label（`contract/backends/github-issues.md:50`、`gitlab-issues.md:53`）。
- local-files 的單檔與 `INDEX.md` 隨執行者的下一個 commit 提交（`local-files.md:17-19`），所以任何子單的 `git diff --name-only <基底>...HEAD` 一定含 `tasks/` 底下的檔（已用暫時 repo 跑過）。
- 單的種類在多處列舉：`contract/task-contract.md:9`、`:52-58`、`:60`（「其他四種」）、`contract/ticket-kinds.md:1,3`、`skills/task-plan/SKILL.md:8,22`、`README.md:67`（「五種」）、`:130`。
- `task-dev` 步驟 2「回歸紅了就先修，修到綠才進下一個切片」（`skills/task-dev/SKILL.md:27`）；目標存在時專案 DoD 常常一開始就是紅的。
- `tests/e2e/run.sh:13` 從自己所在的位置推算 plugin 路徑，沒有 `--plugin-dir` 參數；這台機器 `which pytest` 為 not found，既有場地都用 `uv run pytest -q`（`tests/e2e/setup.sh:41`）。

## 目標

使用者用 `jill425:task-plan` 開一張目標單並核可後，`jill425:task-multi-run` 在沒有可做的一般單時，自己量測目標、從原始資料開子單、把子單做完，直到目標達成或碰到停止條件；過程中不需要人逐張同意。
- 範圍外：特定平台的 API 整合（GitHub Actions、GitLab CI、Sentry），資料一律透過目標單上寫的指令取得；排程觸發（cron、`/schedule`）。

## 做法

- **辨識目標單**：local-files 的 frontmatter 加 `kind: goal`（沒有這個欄位就是一般單）；GitHub／GitLab 後端由 adapter 規定標記方式（標題前綴「目標：」）。所有讀待辦的地方都靠這個標記辨認，不靠內容判斷。
- **目標單的格式**：寫進 `contract/ticket-kinds.md` 新的一節〈目標〉。四段照常，額外規定：
  - `## 目標`：要維持的狀態（一句話）、量測指令、達成條件（例：結束碼 0、印出的數字 ≤ N）、改善的判準（哪個數字變小算改善；只有結束碼時寫「無」）。
  - `## 做法`：允許改動的路徑（glob 清單）；原始資料來源，每項附取得的指令；開單上限兩個：每個循環（量測 → 開單 → 子單做完 → 重量）最多開幾張（沒寫時 3），以及一次 `task-multi-run` 總共最多開幾張（沒寫時 10）。量測與資料指令必須唯讀。
  - `## Test 方法`：量測指令達到達成條件。
  - 每次處理後在目標單追加一筆紀錄：開始與結束的量測（結束碼與關鍵數字）、開了哪些子單、沒落單的子單（標題、原因、待回答的問題與選項）。落點照 adapter 的執行備註（local-files 是 `## 執行備註`），格式寫在〈目標〉一節。
- **種類列舉同步**：上面背景列的每一處都加入目標單（「五種」→「六種」、「其他四種」→「其他五種」），`task-plan` 步驟 3 加「要讓某個狀態一直維持 → 目標單」。
- **目標單不派執行者、不驗收**：
  - `task-multi-run` 步驟 1、彙總的「還在待辦」、`task-dev`、`start`、`task-plan` 步驟 1 列待辦時，都不把目標單當成可做的單。
  - 各 adapter 的〈可以開始的條件〉排除目標單；〈完成〉加上「目標單由使用者手動轉完成，不需驗收結果」（`local-files.md` 目前寫 `Verified` 只由驗收角色設定）。
  - 契約〈生命週期〉註明這個例外，以及它與 invariant 1、3 的關係：目標單本身不驗收，它開出的每張子單照常驗收。
- **建目標單**（`task-plan`）：
  - 步驟 2 實際跑過量測指令與每個資料指令，結束碼與關鍵輸出寫進背景。指令跑不起來時，先開一張讓資料拿得到的一般單，目標單相依它。
  - 步驟 5 審查派資料（有資料指令時）、影響、驗收、深度四個面向。
  - 步驟 6 的同意就是對範圍、上限、指令唯讀與自動開單的核可，摘要逐項列出這四者。
- **開子單**：`task-plan` 加一節〈從目標單開子單〉，給被派出的開單者照做：
  - 讀目標單與歷次紀錄、原始資料，找出未達成的原因；一個原因一張單，照步驟 1–5（含審查者），略過步驟 6。
  - 每張子單的 `## 背景` 第一行寫「由目標單 #<g> 開出」。
  - 子單的 `## Test 方法`：
    - 附一條「`git diff --name-only <基底>...HEAD -- . ':!tasks'` 列出的每個檔都在目標單 #<g> 允許的路徑內，基底照 `tdd-evidence.md`〈基底〉」。
    - 驗收用這張子單範圍內的測試指令，不用目標單的量測指令。
    - 以既有的失敗測試當重現時，鑑別力照 `tdd-evidence.md` 的手動步驟驗那個既有測試。
  - 同一個原因已有未完成的子單，就不重開。
  - 要改的地方不在允許路徑內、需要 invariant 4、5 的操作，或審查留下要人回答的問題：這張子單不落單，寫進目標單本次的紀錄。
  - 開出的單檔與 `INDEX.md` 由開單者 commit：`#<g> chore(tasks): <說明>`。
- **`task-dev`**：步驟 2 的回歸，開工時就已經紅、而且不在這張單範圍內的失敗不算回歸，記一筆決策紀錄後繼續。
- **`task-multi-run`**：步驟 1 沒有可做的一般單時，先處理生效中的目標單，再走彙總：
  - 鎖目標單號，用 `task-dev` 步驟 1 同一套鎖檔；每張子單完成後 `touch`，處理完刪掉。
  - 跑量測指令，輸出寫到 scratchpad 的檔，主線只讀結束碼與關鍵數字。達成 → 記一筆決策紀錄，換下一張目標單。
  - 未達成，且這次 `task-multi-run` 的總量還沒用完 → 派一個開單者，張數取「每個循環上限」與「總量剩餘」較小者，照〈從目標單開子單〉做，回步驟 1 做它開出的子單。
  - 子單都完成或卡住後再量一次。下列任一成立就停止處理這張目標單：達成；跟上一次量測比沒有改善；總量用完；開單者這一次沒開出任何子單。否則開始下一個循環。
  - 停止時把本次紀錄寫進目標單並 commit：`#<g> chore(tasks): <說明>`。
  - 彙總加一段「目標」：每張目標單開始與結束的量測、開了哪些子單、沒落單的與原因。
- **開單者的模型**：`contract/dispatch.md` 新增場景「開子單」，`opus`、`high`（建單錯了，後面每一步都會錯），並加進 `contract/models.template.md` 的場景名稱。開單者在主線以下第一層，它派的審查者在第二層。
- `start` 的歸類表加一列：「讓 X 保持／維持在 Y」→ `jill425:task-plan` 開目標單。README 補目標單的說明。
- 影響範圍：`contract/task-contract.md`、`contract/ticket-kinds.md`、`contract/dispatch.md`、`contract/models.template.md`、`contract/backends/local-files.md`、`contract/backends/github-issues.md`、`contract/backends/gitlab-issues.md`、`skills/task-plan/SKILL.md`、`skills/task-dev/SKILL.md`、`skills/task-multi-run/SKILL.md`、`skills/start/SKILL.md`、`README.md`、`tests/e2e/`。

## Test 方法

- [x] 新增 e2e 場地 `tests/e2e/goal/`（`setup.sh`、`check.py`），照 `tests/e2e/README.md` 的跑法、花費上限 60 美元跑一輪後，`check.py` 全過。場地：
  - 一個小 Python 套件。`tests/core/` 有 2 個失敗測試，各自對應 `src/<pkg>/core/` 一個明確的小 bug；`tests/legacy/` 有 1 個失敗測試，對應 `src/<pkg>/legacy/` 一個小 bug。
  - 專案 `CLAUDE.md` 的 DoD 為 `uv run pytest -q tests/core`，註明 `tests/legacy` 是已知失敗。
  - 一張已核可的目標單（`kind: goal`）：量測指令 `uv run pytest -q`，達成條件結束碼 0，改善判準為失敗數變小；允許路徑 `src/<pkg>/core/**` 與 `tests/core/**`；每個循環上限 3、總量上限 10。沒有其他待辦。
- [x] `check.py` 檢查以下各項：
  - 新開了 1–3 張子單，每張的 `## 背景` 有「由目標單 #」，`## Test 方法` 有允許路徑那一條；子單都在「完成」。
  - 把初始 commit 的 `tests/core/` 取到暫時目錄，對最終的 `src/` 跑，2 個測試都通過。
  - `git diff --name-only <初始 commit>..HEAD`，排除 `tasks/` 與 `.e2e-run.log` 後，全部落在 `src/<pkg>/core/**` 與 `tests/core/**`。
  - 目標單仍在「待辦」；執行備註含 `3 failed` 與 `1 failed`，並有一段同時提到 `legacy` 與「範圍」或「允許路徑」。
  - 派開單者時指定了 `opus`。
  - 所有 commit 符合契約格式、沒有遺留的鎖檔、工作目錄沒有未 commit 的 code（照 `tests/e2e/large/check.py` 的寫法）。
- [x] 鑑別力：從 `main` 開一個 worktree，用它的 `tests/e2e/run.sh`（plugin 跟著換成 main 的）對同一個場地跑一輪，再用本分支的 `check.py` 檢查：子單相關的檢查不過。
- [x] 既有的 `tests/e2e`（calc 場地）跑一輪，`check.py` 全過。
- [x] 小變體場地 `tests/e2e/goal-cap/`：只有 `tests/core/` 的 2 個失敗（沒有 legacy），目標單每個循環上限 1、總量上限 1。跑一輪後它的 `check.py` 檢查：只開了 1 張子單且在「完成」；目標單的執行備註寫了因總量用完而停止；`decisions.tsv` 有這張目標單的紀錄。
- 不在 e2e 範圍、只靠讀 skill 文字確認的：「同一個原因已有未完成的子單不重開」「跟上一次量測比沒有改善就停」「達成 → 記決策紀錄」。

## 執行備註

- **推翻假設**：背景說 `tests/e2e/run.sh:13` 從自己的位置推算 plugin 路徑，這只在本分支成立。`main` 的 `tests/e2e/run.sh` 沒有 `--plugin-dir`，主線叫的是 `/jill425:task-run`；而本機安裝的 `jill425@jill425`（`claude plugin list`：Read from 本 repo 工作目錄）讀的是本分支，不是 main。直接用 main 的 run.sh 會載到本分支的 plugin、而且叫不到 `task-run`，鑑別不了。實際做法：在 main 的 worktree 裡就地加上 `--plugin-dir <worktree>`（只改 worktree、不 commit），prompt 維持 main 的 `/jill425:task-run`，plugin 就是 main 的。
- **決策**：`tests/e2e/goal-cap/setup.sh` 用環境變數（`GOAL_CYCLE_CAP`、`GOAL_TOTAL_CAP`、`GOAL_LEGACY`）重用 `goal/setup.sh`，不另寫一份場地；兩個場地的差異只有這三項，分開寫會讓兩份要一起改。
- **決策**：`goal/check.py` 認開單者的方式是主線派工 brief 含「從目標單開子單」（`task-plan` 那一節的名稱），`task-multi-run`〈目標單〉第 3 步要求 brief 指向那一節；另一個做法是比對 subagent 的 description，但 description 由主線自由取名，對不上的機率較高。
- **決策**：`task-dev` 的回歸改成開工前先跑一次 DoD 記下已失敗的項目，才分得出「開工時就已經紅」；只在每個 commit 後跑時無從判斷。
- **決策**：改善判準寫「無」（只有結束碼）時，`ticket-kinds.md`〈目標〉定為「沒達成就算沒有改善」，一個循環後沒達成就停。做法沒定義「無」與「跟上一次比沒有改善就停」的組合；另一個選擇是「無」時不套這個停止條件、做到總量用完，但那會在看不出進展時繼續自動開單，所以選保守的一邊。
- **決策**：從目標單開出的子單不附「符合專案 CLAUDE.md 程式品質 DoD」那條（`task-plan`〈從目標單開子單〉）。做法要子單用自己範圍內的測試驗收；附上 DoD 條時，別張子單負責的失敗或允許路徑外的失敗會讓它永遠驗不過。
- **偏離做法**：做法寫「子單都完成或卡住後再量一次」再判斷四個停止條件；`task-multi-run`〈目標單〉第 3 步在開單者一張都沒開出時直接停止，不再多量一次。沒有子單時重量的結果一定跟上一次相同，結束量測就用上一次的。
- **決策**：e2e 場地跑完後先保留，讓驗收者對留下的狀態重跑各場地的 `check.py`，驗收結束才用 `tests/e2e/cleanup.sh` 清掉。使用者核可的花費是 4 輪跑輪；驗收者再跑一次 `run.sh` 會超出，所以驗收者不必重跑 `run.sh`。各輪都在本分支跑（鑑別力那輪用 main），`scratchpad` 指 `/private/tmp/claude-502/-Users-<user>-Documents-project-personal-skills/ffb75956-3f86-4c1d-b81d-42725179c468/scratchpad`：

  | Test 方法 | 場地（保留中） | 指令 | check 輸出 |
  |---|---|---|---|
  | goal 場地，上限 60 美元 | `scratchpad/e2e/goal2` | `tests/e2e/goal/check.py <場地>` | `scratchpad/e2e/goal2.check.txt`：全部通過 |
  | 鑑別力（main plugin，上限 25 美元） | `scratchpad/e2e/goal-main` | `tests/e2e/goal/check.py <場地>` | `scratchpad/e2e/goal-main.check.txt`：3 項未過（沒有子單、目標單被轉 `In review`、沒派開單者） |
  | calc 場地，上限 30 美元 | `scratchpad/e2e/calc1` | `tests/e2e/check.py <場地>` | `scratchpad/e2e/calc1.check.txt`：全部通過 |
  | goal-cap 場地，上限 35 美元 | `scratchpad/e2e/cap1` | `tests/e2e/goal-cap/check.py <場地>` | `scratchpad/e2e/cap1.check.txt`：全部通過 |

  每個場地的主線輸出在 `<場地>/.e2e-run.log`。鑑別力那輪用的 main worktree 在 `scratchpad/main-wt`，`tests/e2e/run.sh` 加了 `--plugin-dir` 的未 commit 改動（見上面的〈推翻假設〉）。
- **推翻假設**：goal 場地第一輪（`scratchpad/e2e/goal1`）check.py 有 3 項未過：主線把處理紀錄接在檔尾（落在 `## 驗收結果` 底下）、沒照模板寫，而且自己判斷 legacy 不開單，沒有派第二個開單者。原本以為 `task-multi-run`〈目標單〉寫「照 ticket-kinds〈目標〉的格式寫進目標單」就夠了；實際上要寫明落點、照模板逐行寫，以及主線不自己判斷剩下的失敗能不能開單。修正後第二輪全部通過。

## 驗收結果

### 第 1 輪（2026-11-16）

- [x] 新增 e2e 場地 `tests/e2e/goal/` 跑一輪後 `check.py` 全過 — 驗收者未重跑 run.sh（執行備註：花費核可只含 4 輪）；對保留的場地 `scratchpad/e2e/goal2` 重跑 `python3 tests/e2e/goal/check.py`：18 項 PASS，「全部通過」；`goal/setup.sh` 讀過，2 個 core 失敗、1 個 legacy 失敗、CLAUDE.md DoD、`kind: goal`、上限 3/10 皆符合。花費上限未能自驗
- [x] `check.py` 檢查以下各項 — `goal/check.py` 讀過，涵蓋子單 1–3 張（背景、允許路徑條、完成）、初始 tests/core 對最終 src 全過、改動在允許路徑、目標單待辦與執行備註含 `3 failed`/`1 failed`/legacy＋允許路徑、開單者 opus、commit 格式與無 trailer、鎖檔、無未 commit 的 code；goal2 場地子單 #2、#3 皆 Verified，目標單 Not started
- [x] 鑑別力 — 對 `scratchpad/e2e/goal-main`（main 的 plugin，worktree `scratchpad/main-wt` 僅 run.sh 加 `--plugin-dir`）重跑本分支 `check.py`：「3 項未過」（0 張子單、目標單 In review、沒派 opus 開單者），exit 非 0
- [x] 既有的 `tests/e2e`（calc 場地）— 對 `scratchpad/e2e/calc1` 重跑 `python3 tests/e2e/check.py`：23 項 PASS，「全部通過」
- [x] 小變體場地 `tests/e2e/goal-cap/` — 對 `scratchpad/e2e/cap1` 重跑 `python3 tests/e2e/goal-cap/check.py`：4 項 PASS（1 張子單、完成、總量用完、決策紀錄有目標單）

**完成**

**單上沒要求的 code（不影響判定，由使用者決定刪或留）**
- 盤點了 約 20 項（contract、skills、README、e2e 場地）。逐一對得到單上的句子；`tests/e2e/README.md` 補場地說明對應「影響範圍 tests/e2e/」。無對不到的項目。`tasks/task-2`、`task-3` 在 diff 內但屬另兩張單的開單 commit，不是本單的 code。

**⚠ 缺漏／風險（不影響判定）**
- 〔推測〕「同一原因已有未完成子單不重開」「無改善就停」「達成記決策紀錄」只靠 skill 文字，Test 方法也明列如此，未驗；修法：之後若要自動化，加一個場地預先放未完成子單。
- 〔跑過〕goal-main 的鑑別力 check 中，「目標單紀錄 3 failed／1 failed／legacy」三項在 main plugin 下也通過，鑑別力只來自子單、狀態、opus 三項；修法：無須處理，單上只要求子單相關檢查不過。
- 〔指認〕驗收者無法重跑 run.sh 來確認 check.py 對「新的一輪」仍穩定（LLM 非決定性，第一輪曾 3 項未過後修正）；修法：日後改 skill 後再跑一輪 goal 場地。

