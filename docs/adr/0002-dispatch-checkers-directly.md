# 0002 計畫審查直接派 task-checker，不經過 fork 型 skill

狀態：採用

## 背景

`jill425:task-plan` 落單前要從資料、影響、驗收（必要時再加深度）幾個面向同時審草稿。當時檢查方法寫在 fork 型 skill `jill425:draft-review` 裡，同一個 fork 型 skill 連叫幾次會排隊，幾個面向就變成一個接一個跑。

## 決定

`task-plan` 在同一則訊息裡直接派幾個 `jill425:task-checker`，brief 叫它們照檢查方法的檔審查（`skills/task-plan/SKILL.md` 步驟 5）。檢查方法後來不再是一支 skill，搬到 `skills/task-plan/references/draft-review.md`：skill 入口只剩手動叫用一種用途，而且沒有人用。

## 取捨

- 用檔案路徑引用檢查方法，而不是叫用 Skill 工具。檢查方法改了，`task-plan` 不需要跟著改，但兩者的關係只寫在 brief 裡。
- 不能手動叫用、一次只審一個面向；要重審既有的單，走 `jill425:task-plan`〈修改既有單〉。
- 平台改成 fork 型 skill 可以並行時，可以改回一支 skill。
