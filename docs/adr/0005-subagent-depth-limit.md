# 0005 subagent 層數限制寫在契約裡

狀態：採用

## 背景

原本的 `task-executor` agent 已併進 `jill425:task-dev`，改由 `jill425:task-multi-run` 派一般 subagent 照 `task-dev` 做。這樣一來，執行者在第一層，它派的收尾審查者、驗收者、檢查者在第二層，`code-attack` 的攻擊者（當時這一步還在 `code-impact` 裡）與 `code-design` 的設計者在第三層。

Claude Code 的 sub-agents 文件寫明預設最多到主對話以下三層（"up to three layers below the main conversation"）。設計當時評估過：`task-multi-run` → `task-dev` → `code-impact` → 攻擊者剛好碰到這個上限，可以跑，但沒有餘裕。

## 決定

主線以下最多三層，第三層不能再派；驗收者與檢查者不再派 subagent（`contract/dispatch.md`〈慣例〉第 7 條）。這條不是自己訂的上限，而是把平台的上限寫出來，讓每個角色知道自己在第幾層、還能不能往下派，不會設計出到第四層才會失敗的流程。

## 取捨

- Matt Pocock 認為該由 harness 擋住遞迴，不該寫在 skill 的文字裡：每次執行都要花 token，而且只保護到寫了這段的 skill。這裡寫的是平台既有的上限，不是自己擋遞迴；平台的上限改變時，這條要跟著改。
- Addy Osmani 主張深度最多一層。目前的工作流需要第二層的獨立檢查（做事與驗收分離，invariant 1），收斂到一層就要改成由主線派所有檢查者。

出處：當時的設計討論（本機對話紀錄 `2ddd1069`）、合併 `task-executor` 那次改動的 diff。
