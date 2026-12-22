# 0010 issue 後端的單各自在固定位置的 worktree 做，commit 只收指名的檔

狀態：採用

## 背景

adapter 原本只寫 `git switch -c <編號>-<slug>`：在主目錄、從當下的 HEAD 切。連做兩張互不相依的單時，第二張會從第一張的分支切出；主目錄裡使用者還沒 commit 的改動也跟著換分支。`dispatch.md` 另寫同時做時「在 scratchpad 開 worktree」，而 scratchpad 重開機會被清。

實際使用時，主線已經改成替每張單在專案的 `.claude/worktrees/` 開 worktree、從遠端的整合分支切出。另外有兩張單各一次把不屬於它的檔帶進 commit：一次是主目錄還沒 commit 的本機改動，一次是 worktree 的補件（symlink）。兩次都是整個 stage（`git add -A`）造成的，都到計畫對照或驗收才被列出來。

## 決定

- issue 後端：一張單一條分支、一個 worktree，放在專案的 `.claude/worktrees/<編號>-<slug>`，從 `origin/<整合分支>` 切出（adapter §6）。整合分支讀 git 記的預設分支（0015）。
- commit 只 stage 指名的路徑（契約〈git commit〉）。`hooks/commit-check.sh` 在有〈Task 單〉宣告的專案擋 `git add -A`、`git add .`、`git add -u`、`git commit -a`。
- worktree 的補件與 `.claude/worktrees/` 本身，`git status` 看得到時寫進 `info/exclude`。

## 取捨

- local-files 後端照舊在主目錄做：單檔與看板跟 code 一起進版控，分到別的 worktree 會互相衝突。它靠開工時記下的 `git status` 與 stage 檢查擋住別的改動。
- 光有 worktree 擋不住補件被帶進 commit，所以 stage 檢查與 worktree 一起做。
- stage 檢查是絆線：只比對常見寫法，工作目錄在 scratchpad 或暫存目錄時不管，也只管有宣告的專案。多檔的改動要逐個指名，比 `git add -A` 多打幾個字。heredoc 內文裡剛好在行首的 `git add -A` 也會被擋（例如在有宣告的專案裡用 heredoc 寫說明文件），這是已知的誤擋。
- worktree 留在專案目錄下，重開機不會消失，但也不會自己消失：單關閉後要清（`scripts/tasks.py cleanup`，見 0011）。
