#!/usr/bin/env bash
# task-dev 執行者還沒用〈交回〉格式就交件或結束回合時擋下，要它在前景等完、做完再交回（dispatch.md〈慣例〉10）。
# - PreToolUse(SubagentHandback)：交件內容沒有「結果：完成｜等待決定」就 deny。互動 session 的背景 subagent 靠這個工具交件，交出去主線就收到了，等到 SubagentStop 才擋已經太晚。
# - SubagentStop：前景或 claude -p 的 subagent 以最後的文字當報告，結束回合時檢查。
# 認執行者：讀 subagent 自己的對話紀錄。叫用過 Skill jill425:task-dev，或讀過 skills/task-dev/SKILL.md 而且 brief 含 jill425:task-dev。
# 已交回：last_assistant_message、最後一段 text、最後一則非自動通知（系統通知、hook 回饋）的使用者訊息之後的 SubagentHandback，任一則有「結果：完成」，或有「結果：等待決定」加上寫了問題的「等待決定：」一行（〈交回〉格式）。欄名加粗、寫成清單項都算。
# 同一個 agent 連擋 3 次後放行並歸零（docs/adr/0009）：上次擋下超過 5 分鐘才又停住，表示中間做了事，從頭算。計數放在 ${TMPDIR:-/tmp}/jill425-stop-check/。
# JILL425_STOP_CHECK=off：關閉。找不到 jq、輸入壞掉、讀不到紀錄時放行。
[[ ${JILL425_STOP_CHECK:-on} == off ]] && exit 0
command -v jq >/dev/null || { echo "executor-stop-check：找不到 jq，略過停住檢查" >&2; exit 0; }
input=$(cat)
field() { jq -r --arg k "$1" '.[$k] // "" | tostring' <<<"$input" 2>/dev/null; }
agent_id=$(field agent_id) || exit 0
tool=$(field tool_name)
[[ -n $tool && $tool != SubagentHandback ]] && exit 0
transcript=$(field agent_transcript_path); main=$(field transcript_path); last=$(field last_assistant_message)
[[ -n $tool ]] && last=$(jq -r '.tool_input.message // "" | tostring' <<<"$input")
if [[ -z $transcript && -n $agent_id && $main == *.jsonl ]]; then
  transcript="${main%.jsonl}/subagents/agent-$agent_id.jsonl"
fi
[[ -n $transcript && -f $transcript ]] || exit 0

verdict=$(jq -nR -r --arg last "$last" --arg tool "$tool" '
  def texts: .message.content
    | if type == "string" then [.]
      elif type == "array" then [.[] | select(type == "object" and .type == "text") | .text // ""]
      else [] end;
  def blocks: [.[] | select(.type == "assistant") | .message.content | select(type == "array") | .[] | select(type == "object")];
  def handed_back: test("結果\\**[:：]\\s*\\**\\s*完成")
    or (test("結果\\**[:：]\\s*\\**\\s*等待決定") and test("(^|\\n)\\s*([-*]\\s+)?\\**等待決定\\**[:：]\\s*\\**\\s*\\S"));
  def automated: test("^\\s*(\\[SYSTEM NOTIFICATION|<task-notification>|<system-reminder>|Stop hook feedback:)");
  [inputs | fromjson? | select(type == "object")] as $rows
  | ([$rows[] | select(.type == "user")][0] // {} | texts | join(" ")) as $brief
  | ($rows | blocks | map(select(.type == "tool_use"))) as $uses
  | ($uses | any(.name == "Skill" and .input.skill == "jill425:task-dev")
     or ($uses | any(.name == "Read" and ((.input.file_path // "") | tostring | endswith("skills/task-dev/SKILL.md"))))
        and ($brief | contains("jill425:task-dev"))) as $executor
  | ([$rows | to_entries[] | select(.value.type == "user")
      | select([.value | texts[] | select(test("\\S")) | select(automated | not)] | length > 0) | .key] | max // -1) as $prompt
  | if $tool != "" then [$last] else [$last,
     ($rows | blocks | map(select(.type == "text") | .text // "") | last // ""),
     ($rows[($prompt + 1):] | blocks | map(select(.type == "tool_use" and .name == "SubagentHandback") | .input.message // "" | tostring) | last // "")] end
  | if ($executor | not) then "pass" elif any(.[]; handed_back) then "done" else "stop" end
' "$transcript" 2>/dev/null) || exit 0

state_dir="${TMPDIR:-/tmp}/jill425-stop-check"
key=$(printf %s "${agent_id:-$transcript}" | cksum | tr ' ' '-')
state="$state_dir/$key"
case $verdict in
  done) rm -f "$state"; exit 0 ;;
  stop) ;;
  *) exit 0 ;;
esac
mkdir -p "$state_dir" 2>/dev/null || exit 0
[[ -n $(find "$state" -mmin +5 2>/dev/null) ]] && rm -f "$state"
count=$(( $(cat "$state" 2>/dev/null || echo 0) + 1 ))
if (( count > 3 )); then
  rm -f "$state"
  exit 0
fi
echo "$count" > "$state"

how="背景指令就讀它的輸出檔；還沒跑完就在前景等（Bash timeout 設 600000，或 \`until <完成條件>; do sleep 10; done\`）。在等背景 skill 或 subagent 的報告（例如 slice-check）時，先把前景能做的做完；沒有可做的，就把它還沒回來這件事寫進〈交回〉。做完後交〈交回〉格式的報告，要含「結果：完成」；被鎖或要人決定時寫「結果：等待決定」，並另起一行「等待決定：」寫要人決定什麼（被鎖就寫誰持有鎖）。有 SubagentHandback 工具時，報告用它交。"
if [[ -n $tool ]]; then
  reason="jill425：你是 task-dev 的執行者（subagent）。這份交件沒有〈交回〉格式，交出去派你的一方只會收到這段文字，它就當你做完了（dispatch.md〈慣例〉10）。$how"
  jq -n --arg r "$reason" '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
else
  reason="jill425：你是 task-dev 的執行者（subagent）。現在結束回合，派你的一方只會收到你最後這段文字，不是〈交回〉報告（dispatch.md〈慣例〉10）。$how"
  jq -n --arg r "$reason" '{decision: "block", reason: $r}'
fi
