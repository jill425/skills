#!/usr/bin/env bash
# 單的鎖檔：避免兩個 session 同時做同一張單。鎖檔在 git 目錄下（worktree 共用），2 小時沒更新視為過期。
# 用法：task-lock.sh check|acquire|touch|release <單號>
#   check：鎖檔 2 小時內有更新就印出它的內容、結束碼 1；否則結束碼 0。不寫入。
#   acquire：同 check，沒被鎖時寫入開始時間與分支。
#   touch：每次 commit 後跑，更新時間。release：交回時跑，刪掉鎖檔。
set -euo pipefail
(( $# == 2 )) || { echo "用法：$0 check|acquire|touch|release <單號>" >&2; exit 2; }
dir="$(git rev-parse --git-common-dir)/jill425"
lock="$dir/task-$2.lock"
held() { [[ -f $lock && -n $(find "$lock" -mmin -120) ]]; }
case $1 in
  check|acquire)
    if held; then
      echo "另一個 session 正在做這張單（鎖檔 2 小時內有更新）：$lock" >&2
      cat "$lock"
      exit 1
    fi
    [[ $1 == check ]] && exit 0
    mkdir -p "$dir"
    printf '%s\t%s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$(git branch --show-current)" > "$lock" ;;
  touch) [[ -f $lock ]] && touch "$lock" || { echo "沒有鎖檔：$lock" >&2; exit 1; } ;;
  release) rm -f "$lock" ;;
  *) echo "用法：$0 check|acquire|touch|release <單號>" >&2; exit 2 ;;
esac
