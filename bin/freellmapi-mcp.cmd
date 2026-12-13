@echo off
rem MCP launcher for FreeLLMAPI, used by claude_desktop_config.json.
rem stdout is the MCP channel: everything except the final npx must print nothing.
setlocal DisableDelayedExpansion

rem FreeLLMAPI has no autostart: open it if the router is down, wait up to 45s.
curl.exe -s -m 2 -o nul http://127.0.0.1:31415/ >nul 2>&1 && goto up
start "" explorer.exe "shell:AppsFolder\TashAhmed.FreeLLMAPI_6nczed04ys4da!FreeLLMAPI" >nul 2>&1
for /l %%i in (1,1,45) do (
  curl.exe -s -m 1 -o nul http://127.0.0.1:31415/ >nul 2>&1 && goto up
  ping -n 2 127.0.0.1 >nul 2>&1
)
echo FreeLLMAPI router did not start on 127.0.0.1:31415 1>&2
exit /b 1

:up
rem One source of truth for the key, shared with llmapi-worker.sh.
set "FREELLMAPI_AUTH="
set /p FREELLMAPI_AUTH=<"%USERPROFILE%\.claude\.freellmapi_token"
if not defined FREELLMAPI_AUTH (
  echo Missing key in %USERPROFILE%\.claude\.freellmapi_token 1>&2
  exit /b 1
)
set "FREELLMAPI_AUTH=Bearer %FREELLMAPI_AUTH: =%"
npx -y --prefer-offline mcp-remote@0.15.2 http://127.0.0.1:31415/mcp --allow-http --header "Authorization:${FREELLMAPI_AUTH}"
