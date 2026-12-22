#!/usr/bin/env bash
# task 契約〈git commit〉的兩個檢查，只管主目錄 CLAUDE.md 有 `## Task 單` 一節的專案（契約〈Task 後端〉）：
# - PreToolUse(Bash)：`git add -A`、`git add .`、`git add -u`、`git commit -a` 這類一次 stage 全部的寫法回 deny，要 agent 改用路徑指名。
#   工作目錄在 scratchpad 或暫存目錄時不管。JILL425_STAGE_CHECK=off 可關閉。
# - PostToolUse(Bash)：agent 剛做完的 git commit 訊息不符格式就 exit 2，把問題回饋給 agent 去 amend。
#   讀 git log -1 而不解析 -m；commit 超過 120 秒視為這次沒成功，不檢查舊 HEAD。
# JILL425_COMMIT_CHECK=off 兩個都關。只看 agent 的指令，不裝 git hook、不改任何 git 設定。
[[ ${JILL425_COMMIT_CHECK:-on} == off ]] && exit 0
command -v jq >/dev/null || { echo "commit-check：找不到 jq，略過 commit 檢查" >&2; exit 0; }
input=$(cat)
cmd=$(jq -r '.tool_input.command // ""' <<<"$input")
event=$(jq -r '.hook_event_name // "PostToolUse"' <<<"$input")

# 一行的開頭、或接在 ; & | ( 之後的 git 才算（前面可以有環境變數、git 可以帶 -C、-c 這類選項）；引號裡提到的不算。
git_at="(^|[;&|(])[[:space:]]*([A-Za-z_][A-Za-z0-9_]*=[^[:space:]]*[[:space:]]+)*([^[:space:];&|]*/)?git([[:space:]]+(-[cC][[:space:]]+(\"[^\"]+\"|[^[:space:]]+)|--[a-z-]+(=[^[:space:]]+)?))*[[:space:]]+"

# 這個指令在哪個目錄跑：hook 給的 cwd，指令裡有 cd 或 git -C 就用它。
resolve_dir() {
  local target= dir_re="(cd|git[[:space:]]+-C)[[:space:]]+(\"[^\"]+\"|'[^']+'|[^[:space:];&|]+)"
  dir=$(jq -r '.cwd // "."' <<<"$input")
  [[ $cmd =~ $dir_re ]] && target=${BASH_REMATCH[2]}
  target=${target#[\"\']}; target=${target%[\"\']}
  [[ -n $target ]] && { [[ $target = /* ]] && dir=$target || dir="$dir/$target"; }
  dir=${dir/#\~/$HOME}
  git -C "$dir" rev-parse --git-dir >/dev/null 2>&1
}

# 這個專案有沒有用這套流程：只看標題，不看宣告的值。讀主目錄（所有 worktree 共用的那個工作目錄）的 CLAUDE.md，
# worktree 自己那一份不看：宣告剛補上、還沒併進整合分支時，從舊 commit 切出的 worktree 裡沒有這一節。
declared() {
  local common main
  common=$(cd "$dir" && cd "$(git rev-parse --git-common-dir)" 2>/dev/null && pwd -P) || return 1
  if [[ $common == */.git ]]; then main=${common%/.git}; else main=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null); fi
  grep -qE $'^## Task 單[ \t\r]*$' "$main/CLAUDE.md" 2>/dev/null  # 行尾只容許空白、tab、CR，跟 scripts/tasks.py 一致，不隨 locale 變
}

if [[ $event == PreToolUse ]]; then
  [[ ${JILL425_STAGE_CHECK:-on} == off ]] && exit 0
  # 引號裡的字（commit 訊息、帶空白的路徑）換成佔位字再比，訊息裡提到 -a 不算。
  bare=$(sed -E "s/\"[^\"]*\"/Q/g; s/'[^']*'/Q/g" <<<"$cmd")
  grep -qE "${git_at}(add([[:space:]]+[^;&|]*)?[[:space:]](-A|--all|-u|--update|\.|\./|:/)([[:space:];&|]|\$)|commit([[:space:]]+[^;&|]*)?[[:space:]](--all|-[a-zA-Z]*a[a-zA-Z]*)([[:space:];&|]|\$))" <<<"$bare" || exit 0
  resolve_dir || exit 0
  top=$(git -C "$dir" rev-parse --show-toplevel 2>/dev/null)
  for tmp in "$(jq -r '.scratchpad_dir // ""' <<<"$input")" /tmp /private/tmp "${TMPDIR:-}"; do
    [[ -n $tmp ]] && tmp=$(cd "$tmp" 2>/dev/null && pwd -P)
    [[ -n $tmp && $top == "$tmp"/* ]] && exit 0
  done
  declared || exit 0
  reason="jill425 契約〈git commit〉：只 stage 這張單改的檔。改用 \`git add <路徑>…\` 指名（\`git status --short\` 看得到改了哪些檔），再 \`git commit\` 不帶 -a。開工前就在 \`git status\` 裡的檔與 worktree 的補件不要加。"
  jq -n --arg r "$reason" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
  exit 0
fi

grep -qE "${git_at}commit([[:space:]]|\$)" <<<"$cmd" || exit 0
resolve_dir || exit 0
committed=$(git -C "$dir" log -1 --format=%ct 2>/dev/null)
[[ -n $committed ]] || exit 0
(( $(date +%s) - committed > 120 )) && exit 0
declared || exit 0

msg=$(git -C "$dir" log -1 --format=%B)
subject=$(head -1 <<<"$msg")
grep -qE '^(Merge|Revert|fixup!|squash!|amend!)' <<<"$subject" && exit 0

problems=()
grep -qE '^(#[0-9]+ )?(feat|fix|refactor|test|docs|chore|perf)(\([a-z0-9-]+\))?!?: [^ ]' <<<"$subject" \
  || problems+=("subject 要是 \`#<id> <type>(<scope>): <subject>\`，type ∈ feat|fix|refactor|test|docs|chore|perf，scope 用小寫英數與連字號")
(( $(printf '%s' "$subject" | wc -m) > 72 )) && problems+=("subject 超過 72 字元（含前綴）")
lines=$(grep -c . <<<"$msg")
(( lines > 2 )) && problems+=("訊息只能 1–2 行，目前 $lines 行")
grep -qiE '^[a-z]+(-[a-z]+)*-by: ' <<<"$msg" && problems+=("不加任何 trailer（含 Co-Authored-By）")
if ! grep -qE '^#[0-9]+ ' <<<"$subject" && git -C "$dir" log -30 --format=%s | grep -qE '^#[0-9]+ '; then
  problems+=("這個 repo 的 commit 帶 \`#<id>\`，這筆沒帶；屬於某張單就補上，純雜務可忽略")
fi
(( ${#problems[@]} == 0 )) && exit 0

{
  echo "剛才的 commit 不符 task 契約〈git commit〉（contract/task-contract.md）："
  printf -- '- %s\n' "${problems[@]}"
  echo "目前訊息：$subject"
  echo "尚未 push 就用 \`git commit --amend -m '<修正後訊息>'\` 改掉；已 push 的不要改，回報使用者。"
} >&2
exit 2
