#!/usr/bin/env bash
# PreToolUse(Agent|Task) hook：派 task-dev 執行者或目標單的開單者時不帶 name（dispatch.md〈慣例〉9）。
# 開著 agent teams 時，帶 name 的 Agent 會變成 teammate；它再派的子 agent 交件會失敗或送到主線（docs/adr/0009）。
# 只看這次呼叫的 tool_input：name 非空，且 prompt 是 task-multi-run 給這兩種角色的 brief，就 deny。
# JILL425_NAME_CHECK=off：關閉。找不到 jq 或輸入壞掉時放行。
[[ ${JILL425_NAME_CHECK:-on} == off ]] && exit 0
command -v jq >/dev/null || { echo "agent-name-check：找不到 jq，略過派工 name 檢查" >&2; exit 0; }
input=$(cat)
jq -e '
  (.tool_name // "Agent") as $tool
  | (.tool_input.name // "") as $name
  | (.tool_input.prompt // "" | tostring) as $prompt
  | ($tool == "Agent" or $tool == "Task")
    and $name != ""
    and ($prompt | contains("jill425:task-dev")
         or (contains("task-plan/SKILL.md") and contains("〈從目標單開子單〉")))
' <<<"$input" >/dev/null 2>&1 || exit 0

reason="jill425：派執行者不帶 name。開著 agent teams 時，帶 name 的 Agent 會變成 teammate，它再派的子 agent 交件會失敗或送到主線（dispatch.md〈慣例〉9）。拿掉 name 再派一次；之後要續送訊息，用 Agent 回傳的 agent id 當 SendMessage 的 to。確實要帶 name 時，設 JILL425_NAME_CHECK=off。"
jq -n --arg r "$reason" \
  '{hookSpecificOutput: {hookEventName: "PreToolUse", permissionDecision: "deny", permissionDecisionReason: $r}}'
