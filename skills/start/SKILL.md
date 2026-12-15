---
name: start
description: 入口：依專案現況，把需求、bug、問題或「繼續」交給對應的 skill。
disable-model-invocation: true
---

# jill425:start — 入口

讀現況、讀使用者的話，選一條路，交給對應的 skill。本 skill 只做判斷與交棒，不自己開單或寫 code。

## 1. 看現況（自己查，不問人）

- **專案規則**：專案根目錄有沒有 `CLAUDE.md`，裡面有沒有測試指令或 DoD。
- **task 後端**：照契約〈Task 後端〉的查法查登記表有沒有這個專案。沒有就先不查待辦，後續的 skill 會問 task 放在哪。
- **待辦**：有登記時，跑 `${CLAUDE_PLUGIN_ROOT}/scripts/tasks.py list` 列出待辦、執行中、修正重做的單（它不支援的後端照 adapter 列；契約：`${CLAUDE_PLUGIN_ROOT}/contract/task-contract.md`）；目標單另列，不算可做的單。

## 2. 歸類使用者的話

| 情況 | 判斷依據 | 交給 |
|---|---|---|
| 專案還沒有規則 | 沒有專案 `CLAUDE.md`，或使用者說要開新專案、設定專案規則 | `jill425:project-init` |
| bug | 描述**現在的行為不對**：錯誤訊息、stack trace、「壞了」「跟預期不同」「以前可以」 | `jill425:task-plan`，開 bug 類單（先重現） |
| 需求 | 描述**想要新的或不同的行為** | `jill425:task-plan` |
| 調查、比較、效能 | 要找原因、評估可不可行、比較幾種做法、讓某個數字變好 | `jill425:task-plan`，開調查、原型或效能單 |
| 維持一個狀態 | 「讓 X 保持／維持在 Y」：測試一直全綠、錯誤數不超過 N | `jill425:task-plan`，開目標單 |
| 邊做邊看 | 使用者要一輪說一個需求、每輪自己看過才 commit，最後才開單 | 請使用者打 `/jill425:pair-dev`（只能手動叫用，這裡叫用不了），不開單 |
| 做一張單 | 沒有新需求，指名某張單，或「做」「繼續」而只有一張可做 | `jill425:task-dev` |
| 推進多張 | 「把待辦做完」、要無人值守執行，或有多張可做的單 | `jill425:task-multi-run` |
| 問怎麼運作 | 想知道 code 怎麼運作、這段在做什麼、該放哪一層 | `jill425:code-how`，不開單 |
| 問為什麼 | 想知道為什麼這樣寫、能不能拿掉、什麼時候開始變的 | `jill425:code-why`，不開單 |
| 問會壞到哪 | 想知道改某個 API 欄位、schema、共用模組會影響誰 | `jill425:code-impact`，不開單 |
| 先設計介面 | 只想先定跨模組的介面或架構，還不實作 | `jill425:code-design`，不開單 |
| 同一種錯又出現 | 「又犯了」「每次都要提醒」，或要把某條規則做成檢查 | `jill425:rule-enforce` |
| 部署後確認 | 「#N 已經部署了」「幫我跑部署後確認」 | `jill425:task-multi-run`〈部署後確認〉 |
| 回顧 | 「回顧」「這次學到什麼」，或剛跑完一輪 | `jill425:task-reflect` |

判斷規則：

- **現況優先**：沒有專案 `CLAUDE.md` 時，即使使用者帶來需求或 bug，也先走 `jill425:project-init`；把那個需求記下，初始化完成後接著交給 `jill425:task-plan`。使用者明說不要初始化時例外。
- **bug 或需求分不清**（例如「改成會…」）：問自己「有沒有『本來就該這樣卻沒有』」——有就是 bug，沒有就是需求。仍分不清就當需求，並在交棒時說明。
- **一句話裡有好幾件事**：拆開各自歸類，依 `project-init` → `task-plan` → `task-dev` 或 `task-multi-run` 的順序處理。
- **有單正在執行或待重做，使用者又帶來新需求**：先開新單，再提醒有單在進行中，`jill425:task-dev` 與 `jill425:task-multi-run` 下次會先接它。

## 3. 交棒

用一句話說明「判斷為 X，因為 Y，交給 `jill425:Z`」，然後叫用那支 skill，把使用者的原話完整帶過去。不等確認；判斷錯了，使用者會直接糾正。

`jill425:task-plan` 開完單、使用者也同意後，如果原話有「直接做」「做完」這類要求，接著交給 `jill425:task-dev`（一張）或 `jill425:task-multi-run`（多張）。
