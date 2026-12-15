# jill425 plugin（維護這個 repo）

這個 repo 就是 `jill425` plugin 本身。給使用者看的說明在 `README.md`；這份只寫改這個 repo 時要守的事。

## 先知道

- **改動要發布才生效**：本機從 GitHub marketplace（`jill425/skills`）安裝，用的是安裝時的 cache 副本，不是這裡的工作目錄。發布步驟：commit 並 push 到 `main`，跑 `claude plugin marketplace update jill425` 與 `claude plugin update jill425@jill425`，再 `/reload-plugins` 或重開 session。update 回報已是最新時，先調高 `.claude-plugin/plugin.json` 的 `version` 再推。
- 用詞照 `GLOSSARY.md`；改不掉、日後看起來奇怪的設計決定記在 `docs/adr/`。
- task 單用 local-files 後端，在 `tasks/`。commit 格式照 `contract/task-contract.md`〈git commit〉。
- **這是公開 repo**：檔案、commit 訊息、`tasks/` 單、測試資料都不能出現實際專案名、公司或上游名、內網位址、帳號、email 與個資；從實際專案帶回來的例子一律改寫成通用情境。commit 或 push 前先 grep diff 與訊息；已推上去的洩漏回報使用者，等決定再改歷史。

## 改了什麼就同步什麼

| 改動 | 一起改 |
|---|---|
| 新增、改名、刪除 skill 或 agent | `README.md` 的 Skill 一覽（中英兩段）、`skills/start/SKILL.md` 的路由表 |
| 改寫自 pstack 或其他第三方的內容 | `THIRD_PARTY_NOTICES.md` 的對照表 |
| 新增會自動擋的檢查（hook、腳本） | `contract/enforcement.md` 一列，附怎麼驗它真的會擋；`README.md`〈裝了之後會改變什麼〉 |
| 改契約裡的詞或角色名稱 | `GLOSSARY.md` |
| 新增 `scripts/`、`hooks/` 的檔 | `README.md`〈目錄〉 |

## DoD

- `uv run --with pytest pytest tests/ablation tests/hooks -q` 全綠。
- 改了 `hooks/` 或 `scripts/`：照 `contract/enforcement.md` 該列的「怎麼驗它真的會擋」跑一次。
- 改了 skill、agent 或契約：照 `tests/e2e/README.md` 跑一次端到端（會開真的 `claude -p`，要花時間與額度，先問人）。
