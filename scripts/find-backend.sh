#!/usr/bin/env bash
# 認後端：在本機登記表找目前 repo 那一列（契約〈Task 後端〉）。只讀，不改登記表。
# 用法：find-backend.sh（在專案目錄或它的 worktree 裡跑）
# 鍵是 git remote get-url origin，沒有 remote 用主目錄的絕對路徑；有 remote 卻查無時再用本機路徑查一次。
# 同一個 remote 的不同寫法（https、ssh、有沒有 .git）算同一個鍵。worktree 裡查的是主目錄那一列；路徑經過符號連結也算同一個。
# stdout 印命中的列。結束碼：0 命中一列、1 查無、2 命中多列、3 登記表不存在。
# 命中的是本機路徑、但專案已有 remote 時，stderr 提醒把那一列的鍵換成 remote。
set -uo pipefail
registry=${JILL425_REGISTRY:-$HOME/.claude/task-backends/projects.md}
[[ -f $registry ]] || { echo "登記表不存在：$registry" >&2; exit 3; }

remote=$(git remote get-url origin 2>/dev/null)
path=$(git rev-parse --show-toplevel 2>/dev/null || pwd -P)
common=$(cd "$(git rev-parse --git-common-dir 2>/dev/null)" 2>/dev/null && pwd -P)
[[ $common == */.git ]] && path=${common%/.git}

lookup() { grep -F -- "| \`$1\` |" "$registry"; }

# 登記的路徑經過符號連結時（macOS 的 /var 與 /private/var），比實體路徑。
lookup_path() {
  local rows row key
  rows=$(lookup "$1")
  [[ -n $rows ]] && { printf '%s\n' "$rows"; return; }
  while IFS= read -r row; do
    key=${row#"| \`"}; key=${key%%\`*}
    [[ $key == /* && -d $key ]] || continue
    [[ $(cd "$key" 2>/dev/null && pwd -P) == "$1" ]] && printf '%s\n' "$row"
  done < "$registry"
}

# host/path：去掉協定、帳號、結尾的 .git 與斜線，scp 式的冒號換成斜線。
normalize() {
  local u=${1%/}
  u=${u%.git}
  u=${u#*://}
  [[ ${u%%@*} != */* ]] && u=${u#*@}
  printf '%s' "${u/://}"
}

lookup_remote() {
  local rows row key want
  rows=$(lookup "$1")
  [[ -n $rows ]] && { printf '%s\n' "$rows"; return; }
  want=$(normalize "$1")
  while IFS= read -r row; do
    key=${row#"| \`"}
    [[ $key != "$row" ]] || continue
    [[ $(normalize "${key%%\`*}") == "$want" ]] && printf '%s\n' "$row"
  done < "$registry"
}

if [[ -n $remote ]]; then
  rows=$(lookup_remote "$remote")
  if [[ -z $rows ]]; then
    rows=$(lookup_path "$path")
    [[ -n $rows ]] && echo "命中的是本機路徑那一列；把它的鍵換成 remote：$remote" >&2
  fi
else
  rows=$(lookup_path "$path")
fi
[[ -n $rows ]] || { echo "查無：鍵 ${remote:-$path}${remote:+（也查了 ${path}）}" >&2; exit 1; }
printf '%s\n' "$rows"
(( $(grep -c . <<<"$rows") == 1 )) || { echo "命中多列，不取第一列" >&2; exit 2; }
