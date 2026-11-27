# jill425 plugin（維護這個 repo）

這個 repo 就是 `jill425` plugin 本身。給使用者看的說明在 `README.md`；這份只寫改這個 repo 時要守的事。

## 先知道

- **工作目錄就是線上版本**：marketplace 以 directory 指向這個 repo，本機每個專案用的都是這裡目前 checkout 的檔案，連未 commit 的改動也算。改 skill、契約、hook 時在 `git worktree` 裡做，不要在這裡切分支或留半成品。
- 用詞照 `GLOSSARY.md`；改不掉、日後看起來奇怪的設計決定記在 `docs/adr/`。
- task 單用 local-files 後端，在 `tasks/`。commit 格式照 `contract/task-contract.md`〈git commit〉。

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
