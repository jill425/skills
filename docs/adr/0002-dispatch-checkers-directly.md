# 0002 計畫審查直接派 task-checker，不叫用 draft-review skill

狀態：採用

## 背景

`jill425:task-plan` 落單前要從資料、影響、驗收（必要時再加深度）幾個面向同時審草稿。`jill425:draft-review` 是 fork 型 skill，同一個 fork 型 skill 連叫幾次會排隊，幾個面向就變成一個接一個跑。

## 決定

`task-plan` 在同一則訊息裡直接派幾個 `jill425:task-checker`，brief 叫它們照 `skills/draft-review/SKILL.md` 審查（`skills/task-plan/SKILL.md` 步驟 5）。

## 取捨

- 用檔案路徑引用另一支 skill，而不是叫用 Skill 工具。`draft-review` 改了檢查方法，`task-plan` 不需要跟著改，但兩者的關係只寫在 brief 裡。
- 平台改成 fork 型 skill 可以並行時，可以改回叫用 skill。
