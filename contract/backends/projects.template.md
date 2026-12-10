# Task 後端登記表

哪個專案的 task 記在哪。**這份表只存在本機**（`~/.claude/task-backends/projects.md`，不存在時由執行角色從本範本建立）——後端是個人工具設定，不進任何專案的版控，隊友不會、也不需要看到它。

怎麼查自己那一列、查無時怎麼辦，照 jill425 plugin 的 `contract/task-contract.md`〈Task 後端〉，不在這裡另寫。鍵欄寫成 `` `<鍵>` ``，鍵是 `git remote get-url origin`，沒有 remote 用本機絕對路徑。

| 專案（remote 或路徑） | 後端 | task 位置 | 整合分支 | 備註 |
|---|---|---|---|---|

- **後端**：`github-issues`、`gitlab-issues` 或 `local-files`。
- **task 位置**：issue 所在的 repo（GitHub 填 `owner/repo`，GitLab 填 `group/project`）；跟 code 同一個 repo 時可留空。`local-files` 留空。
- **整合分支**：issue 後端的單要併進哪條分支（例：`main`、`develop`）；task 分支從 `origin/<整合分支>` 切出。`local-files` 留空。

**`tasks/` 存在不代表它是活的後端**——專案可能從本機檔改用 issue，舊資料夾就成了凍結的紀錄。以登記表為準，不把凍結的檔案當成待辦去改。
