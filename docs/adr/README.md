# 設計決定

改不掉、沒有背景會覺得奇怪、而且真的有取捨的決定，一個檔一個。格式：狀態、背景、決定、取捨。被取代時不刪，狀態改成「被 NNNN 取代」，再開新檔。

理由在 repo 裡找不到出處的，寫「理由待作者確認」，不要補一個聽起來合理的理由。

| 編號 | 決定 | 狀態 |
|---|---|---|
| [0001](0001-different-model-checkers.md) | 檢查的一方用跟執行者不同的模型 | 採用 |
| [0002](0002-dispatch-checkers-directly.md) | 計畫審查直接派 task-checker，不經過 fork 型 skill | 採用 |
| [0003](0003-reverse-verify-tests.md) | 用拿掉實作的反向驗證判斷測試有沒有鑑別力 | 採用 |
| [0004](0004-local-registry.md) | 後端登記表只存在本機 | 被 0015 取代 |
| [0005](0005-subagent-depth-limit.md) | subagent 層數限制寫在契約裡 | 採用 |
| [0006](0006-file-line-in-tickets.md) | 單上寫實際讀過的檔案路徑 | 採用 |
| [0007](0007-guard-hook-ask.md) | 破壞性操作用 PreToolUse hook 回 ask | 採用 |
| [0008](0008-editable-issue-body.md) | issue 後端的 body 可以改，改的時候留規劃更新 | 採用 |
| [0009](0009-executor-no-name.md) | 派執行者不帶 name，執行者在前景等結果 | 採用 |
| [0010](0010-worktree-per-ticket.md) | issue 後端的單各自在固定位置的 worktree 做，commit 只收指名的檔 | 採用 |
| [0011](0011-derived-state-script.md) | 單的狀態用腳本推導，驗收結果記驗收版本，清理只列不刪 | 採用 |
| [0012](0012-ticket-tier.md) | 檢查的份量在開單時定成檔次，寫在單上 | 採用 |
| [0013](0013-backout-on-the-ticket.md) | 會部署的單在建單時寫退路，沒有就照實寫沒有 | 採用 |
| [0014](0014-task-pair-user-verified.md) | 邊做邊看的單由使用者親自驗收，不派 task-tester | 採用 |
| [0015](0015-backend-in-claude-md.md) | task 後端宣告寫在專案 `CLAUDE.md`，不用本機登記表 | 採用 |
