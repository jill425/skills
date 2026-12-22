# 0004 後端登記表只存在本機

狀態：被 0015 取代

## 背景

每個專案的單放在 GitHub issue、GitLab issue 或 `tasks/`，各角色開工前要知道是哪一個。

## 決定

記在本機的 `~/.claude/task-backends/projects.md`，不放進專案。後端是個人工具設定，不進任何專案的版控，隊友不會、也不需要看到它（`contract/backends/projects.template.md`）。用 `scripts/find-backend.sh` 查。

## 取捨

- 換電腦或換人就要重新登記。
- 查錯列的風險只存在本機，曾經因為只讀檔頭幾行而讀不到自己那一列，後來改成腳本查（記這件事的單檔已隨 `tasks/` 在 commit `2186458` 移除）。
