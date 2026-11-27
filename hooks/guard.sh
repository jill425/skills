#!/usr/bin/env bash
# PreToolUse hook：契約 invariant 4 的破壞性操作先問人。
# 這是絆線，不是安全邊界：只比對常見的寫法，換個寫法（變數、python、別的工具）就繞得過。安全邊界靠沙箱、權限規則與帳號權限，見 README〈無人值守〉。
# - Bash：rm -rf、git push --force、git reset --hard、刪分支。rm -rf 的目標都在 scratchpad 或暫存目錄（/tmp、/private/tmp、$TMPDIR）時放行。
# - 名稱帶資料庫引擎的 MCP 工具：輸入裡有寫入或 DDL 的 SQL。hook 分不出本機開發庫與正式庫，一律問。
# 回 ask：有人在場時跳出確認；`claude -p` 沒人能回答時 Claude Code 拒絕這個呼叫，理由回給 agent。bypassPermissions 下 ask 是否還會問未經證實，直接回 deny。
# JILL425_GUARD=deny：一律回 deny，無人值守時用，不必靠 ask 被拒絕。JILL425_GUARD=off：關閉。
guard=${JILL425_GUARD:-on}
[[ $guard == off ]] && exit 0
command -v jq >/dev/null || { echo "guard：找不到 jq，略過破壞性操作檢查" >&2; exit 0; }
input=$(cat)
tool=$(jq -r '.tool_name // "Bash"' <<<"$input")
hits=()
nl=$'\n'

if [[ $tool == mcp__* ]]; then
  shopt -s nocasematch
  db_re='sql|postgres|maria|oracle|snowflake|bigquery|redshift|clickhouse|duckdb|supabase|databricks'
  [[ $tool =~ $db_re ]] || exit 0
  sql=$(jq -r '[.tool_input | .. | strings] | join(" ")' <<<"$input" | tr '\n\r\t' '   ')
  write_re='(^|[^[:alnum:]_])(insert[[:space:]]+into|update[[:space:]][^;]*[[:space:]]set|delete[[:space:]]+from|merge[[:space:]]+into|truncate[[:space:]]+table|(drop|alter|create)[[:space:]]+([a-z]+[[:space:]]+)*(table|database|schema|index|view|procedure|function|trigger))[[:space:]]'
  [[ $sql =~ $write_re ]] && hits+=("$tool 的輸入有寫入或 DDL 的 SQL（${BASH_REMATCH[2]}）")
  rule="invariant 4、5：DB 寫入與 DDL 先問人，正式環境只讀。先向使用者說明動哪個資料庫、影響什麼"
else
  cmd=$(jq -r '.tool_input.command // ""' <<<"$input")
  scratch=$(jq -r '.scratchpad_dir // ""' <<<"$input")

  is_temp() {
    local p
    [[ $1 == *..* ]] && return 1
    for p in "$scratch" /tmp /private/tmp "${TMPDIR:-}"; do
      [[ -n $p && ( $1 == "${p%/}" || $1 == "${p%/}"/* ) ]] && return 0
    done
    return 1
  }

  # rm 同時帶遞迴與強制旗標，且有任一目標不在暫存目錄。指令名稱去掉路徑與開頭的反斜線再比（/bin/rm、\rm）。
  rm_rf() {
    local -a w; read -ra w <<<"$1"
    local i=0 r=0 f=0 a t
    while (( i < ${#w[@]} )); do
      t=${w[i]#\\}
      case $t in rm|[!\"\']*/rm) break ;; esac
      ((i++))
    done
    (( i < ${#w[@]} )) || return 1
    local -a targets=()
    for a in "${w[@]:i+1}"; do
      case $a in
        --recursive) r=1 ;; --force) f=1 ;;
        --*) ;;
        -*) [[ $a == *[rR]* ]] && r=1; [[ $a == *f* ]] && f=1 ;;
        *) targets+=("$a") ;;
      esac
    done
    (( r && f )) || return 1
    (( ${#targets[@]} )) || return 1
    for a in "${targets[@]}"; do a=${a#[\"\']}; is_temp "${a%[\"\']}" || return 0; done
    return 1
  }

  # 包在 bash -c、sh -c、eval、ssh 裡的指令：拿掉引號，裡面的指令才比對得到。
  wrap_re='(^|[[:space:];&|(/])((ba|z|da|k)?sh[[:space:]]+(-[[:alnum:]-]+[[:space:]]+)*-[a-z]*c|eval|ssh)[[:space:]]'
  [[ $cmd =~ $wrap_re ]] && cmd=${cmd//[\"\']/ }
  # $(…) 與子 shell 裡的指令也比對；左邊留一個佔位字，`rm -rf $(…)` 才仍然算有目標。
  # 反引號不拆：用 heredoc 寫 Markdown 時，行內程式碼會被當成指令。
  hole=' $_ '
  cmd=${cmd//\$\(/$hole$nl}
  cmd=${cmd//[()]/ }

  git_re='(^|[[:space:]/])git([[:space:]]+(-[cC][[:space:]]+[^[:space:]]+|--[a-z-]+(=[^[:space:]]+)?))*[[:space:]]+'
  segs=${cmd//&&/$nl}; segs=${segs//||/$nl}; segs=${segs//;/$nl}; segs=${segs//|/$nl}
  while IFS= read -r seg; do
    rm_rf "$seg" && hits+=("rm -rf：$seg")
    [[ $seg =~ ${git_re}push([[:space:]].*)?[[:space:]](--force|--force-with-lease|--mirror|-[a-zA-Z]*f[a-zA-Z]*|--delete|-d|\+[^[:space:]]+|:[^[:space:]]+)([[:space:]=]|$) ]] && hits+=("強制推送或刪遠端分支：$seg")
    [[ $seg =~ ${git_re}reset([[:space:]].*)?[[:space:]]--hard([[:space:]]|$) ]] && hits+=("git reset --hard：$seg")
    [[ $seg =~ ${git_re}(branch|update-ref)([[:space:]].*)?[[:space:]](-d|-D|--delete)([[:space:]]|$) ]] && hits+=("刪分支：$seg")
  done <<<"$segs"
  rule="invariant 4：破壞性操作先問人。先向使用者說明動什麼、影響什麼"
fi
(( ${#hits[@]} == 0 )) && exit 0

reason="jill425 契約 ${rule}，等回覆再做；無人值守時把這張單記為卡住。偵測到：$(printf '%s；' "${hits[@]}")"
decision=ask
[[ $guard == deny || $(jq -r '.permission_mode // ""' <<<"$input") == bypassPermissions ]] && decision=deny
jq -n --arg d "$decision" --arg r "$reason" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: $d, permissionDecisionReason: $r}}'
