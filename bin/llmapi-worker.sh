#!/usr/bin/env bash
# Runs one headless Claude Code task through the local FreeLLMAPI router (free models),
# so raw work does not use the Claude plan. Usage: llmapi-worker.sh "task" [extra claude flags]
# The desktop app forces api.anthropic.com, so the proxy must be set here per call.
set -euo pipefail
[ $# -ge 1 ] || { echo "usage: llmapi-worker.sh \"task\" [claude flags]" >&2; exit 2; }
task="$1"; shift
# Ensure only haiku models are used
case "${LLMAPI_MODEL:-haiku}" in
  *haiku*) ;;
  *) echo "Error: Only Haiku models allowed through FreeLLMAPI proxy." >&2; exit 1 ;;
esac

router=http://127.0.0.1:31415
token=$(tr -d '\r\n ' < ~/.claude/.freellmapi_token)

# FreeLLMAPI has no autostart: open it if the router is down, wait up to 45s.
if ! curl -s -m 2 -o /dev/null "$router/"; then
  cmd.exe //c start "" explorer.exe "shell:AppsFolder\\TashAhmed.FreeLLMAPI_6nczed04ys4da!FreeLLMAPI" >/dev/null 2>&1 || true
  for _ in $(seq 45); do curl -s -m 1 -o /dev/null "$router/" && break; sleep 1; done
  curl -s -m 2 -o /dev/null "$router/" || { echo "FreeLLMAPI router is not running on $router" >&2; exit 3; }
fi

# Inside a desktop-app session, inherited CLAUDE_CODE_* vars make claude send the
# host's own Claude login token instead of ANTHROPIC_AUTH_TOKEN (401 + leaks it). Drop them.
unset $(env | cut -d= -f1 | grep -E '^(CLAUDE|CLAUDECODE$|USE_LOCAL_OAUTH$|USE_STAGING_OAUTH$)') 2>/dev/null || true

ANTHROPIC_BASE_URL="$router" ANTHROPIC_AUTH_TOKEN="$token" ANTHROPIC_API_KEY= \
  claude -p "$task" --model "${LLMAPI_MODEL:-haiku}" "$@"
