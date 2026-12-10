#!/usr/bin/env bash
# 單的鎖檔：避免兩個 session 同時做同一張單。鎖檔在 git 目錄下（worktree 共用），2 小時沒更新視為過期。
# 用法：task-lock.sh check|acquire|touch|release <單號>
#   check：鎖檔 2 小時內有更新就印出它的內容、結束碼 1；否則結束碼 0。不寫入。
#   acquire：沒被鎖時寫入開始時間、分支與擁有者；鎖是自己的就接著用；別人的鎖還有效時同 check。
#   touch：每次 commit 後跑，更新時間。release：交回或暫停時跑，刪掉鎖檔；別人還有效的鎖不刪，結束碼 1。
# 擁有者是 CLAUDE_CODE_SESSION_ID，同一個 session 的 subagent 拿到同一個值。沒有這個變數、或鎖檔沒記擁有者時，有效的鎖一律當成別人的。
set -euo pipefail
(( $# == 2 )) || { echo "用法：$0 check|acquire|touch|release <單號>" >&2; exit 2; }
dir="$(git rev-parse --git-common-dir)/jill425"
lock="$dir/task-$2.lock"
owner=${CLAUDE_CODE_SESSION_ID:-}
held() { [[ -f $lock && -n $(find "$lock" -mmin -120) ]]; }
mine() { [[ -n $owner && $(cut -f3 "$lock" 2>/dev/null) == "$owner" ]]; }
refuse() {
  echo "另一個 session 正在做這張單（鎖檔 2 小時內有更新）：$lock" >&2
  cat "$lock"
  exit 1
}
case $1 in
  check) held && refuse; exit 0 ;;
  acquire)
    mkdir -p "$dir"
    # 檢查與寫入要在同一段裡做完，兩個 session 同時搶才只有一方拿到：mkdir 只有一方會成功。
    gate="$lock.gate"
    [[ -d $gate && -n $(find "$gate" -maxdepth 0 -mmin +1) ]] && rmdir "$gate" 2>/dev/null
    tries=0
    until mkdir "$gate" 2>/dev/null; do
      (( ++tries < 25 )) || { echo "另一個 session 正在取這張單的鎖：$gate" >&2; exit 1; }
      sleep 0.2
    done
    trap 'rmdir "$gate" 2>/dev/null' EXIT
    if held; then
      mine || refuse
      touch "$lock"
    else
      printf '%s\t%s\t%s\n' "$(date '+%Y-%m-%dT%H:%M:%S%z')" "$(git branch --show-current)" "$owner" > "$lock"
    fi ;;
  touch) [[ -f $lock ]] && touch "$lock" || { echo "沒有鎖檔：$lock" >&2; exit 1; } ;;
  release)
    if held && [[ -n $owner && -n $(cut -f3 "$lock") ]] && ! mine; then refuse; fi
    rm -f "$lock" ;;
  *) echo "用法：$0 check|acquire|touch|release <單號>" >&2; exit 2 ;;
esac
