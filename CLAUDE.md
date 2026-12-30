# jill425 plugin（維護這個 repo）

這個 repo 就是 `jill425` plugin 本身。給使用者看的說明在 `README.md`；這份只寫改這個 repo 時要守的事。

## 先知道

- **改動要發布才生效**：本機從 GitHub marketplace（`jill425/skills`）安裝，用的是安裝時的 cache 副本，不是這裡的工作目錄。發布步驟：commit 並 push 到 `main`，跑 `claude plugin marketplace update jill425` 與 `claude plugin update jill425@jill425`，再 `/reload-plugins` 或重開 session。update 回報已是最新時，先調高 `.claude-plugin/plugin.json` 的 `version` 再推。
- 用詞照 `GLOSSARY.md`；改不掉、日後看起來奇怪的設計決定記在 `docs/adr/`。
- commit 格式照 `contract/task-contract.md`〈git commit〉。
- **這是公開 repo**：檔案、commit 訊息、task 單（issue、PR 與它們的 comment）、測試資料都不能出現實際專案名、公司或上游名、內網位址、帳號、email 與個資；從實際專案帶回來的例子一律改寫成通用情境。commit 或 push 前先 grep diff 與訊息；已推上去的洩漏回報使用者，等決定再改歷史。

## Task 單

- 後端：`github-issues`

## Skill 與 agent 的命名

- **格式**：`<對象>-<動作>`，小寫英文、數字、連字號，兩段為主、最多三段（`task-multi-run`）；資料夾名與 frontmatter 的 `name` 相同。
- **第一段是對象**，只用下表的字；要加新的先問。

  | 第一段 | 對象 | 例 |
  |---|---|---|
  | `task` | task 單的流程：入口、建單、開發、回顧 | `task-start`、`task-plan`、`task-pair` |
  | `code` | 一段 code、一份 diff 或一個 bug | `code-how`、`code-debug` |
  | `project` | 專案層級的設定與工具 | `project-init` |
  | `doc` | 產出的文件 | `doc-arch` |
  | `proposal` | 別的單位提的提案單 | `proposal-review` |
  | `rule`、`text`、`slice` | 一條規則、一段文字、一個切片 | `rule-enforce`、`text-polish`、`slice-check` |

- **第二段是動作**：做一件事的用動詞原形（`plan`、`attack`）；回答一個問題的用疑問詞（`how`、`why`）；產出一種東西的用它的種類（`arch`、`impact`）。
- **agent**：`task-<角色>`，角色用 -er 結尾（`task-tester`、`task-checker`）。
- **`task-dev` 是保留的開頭**：新名字換別的字開頭（要取 `task-dev-fast` 時改成 `task-fast-dev`）。hook 用「字串含 `jill425:task-dev`」認執行者（`hooks/agent-name-check.sh`、`hooks/executor-stop-check.sh`），以它開頭的名字會被認成執行者。

## 改了什麼就同步什麼

| 改動 | 一起改 |
|---|---|
| 新增、改名、刪除 skill 或 agent | `README.md` 的 Skill 一覽、`skills/task-start/SKILL.md` 的路由表 |
| 改寫自 pstack 或其他第三方的內容 | `THIRD_PARTY_NOTICES.md` 的對照表 |
| 新增會自動擋的檢查（hook、腳本） | `contract/enforcement.md` 一列，附怎麼驗它真的會擋；`README.md`〈裝了之後會改變什麼〉 |
| 改契約裡的詞或角色名稱 | `GLOSSARY.md` |
| 新增 `scripts/`、`hooks/` 的檔 | `README.md`〈目錄〉 |

## DoD

- `uv run --with pytest pytest tests/hooks -q` 全綠。
- 改了 `hooks/` 或 `scripts/`：照 `contract/enforcement.md` 該列的「怎麼驗它真的會擋」跑一次。
- 改了 skill、agent 或契約：照 `tests/e2e/README.md` 跑一次端到端（會開真的 `claude -p`，要花時間與額度，先問人）。
