# Free-model worker (FreeLLMAPI)

`~/.claude/bin/llmapi-worker.sh "task" [claude flags]` runs a headless task through the local FreeLLMAPI router (127.0.0.1:31415), which sends it to a free model. It opens FreeLLMAPI if it isn't running.

- Use it for bulk, low-risk work. Check its output before using it: free models are weaker.
{{#IF_USAGE_RULE}}
- **Over {{USAGE_THRESHOLD}}% of the 5-hour limit** (check with `mcp__ccd_session_mgmt__get_usage` when available): the main session only plans and checks, and pushes as much work as it can to the worker.
{{/IF_USAGE_RULE}}
- If FreeLLMAPI returns 429 (free keys paused) or is not running, say so once and do the work normally.
