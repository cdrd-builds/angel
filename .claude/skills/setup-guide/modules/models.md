# Model use: {{MAIN_MODEL_LABEL}}

I want the cheapest model that can do each job well. The main session runs `{{MAIN_MODEL}}`.

- **Subagents:** every Agent tool call passes `model: "{{SUBAGENT_MODEL}}"` unless the task needs deeper reasoning; then use `"opus"` and say why.
- **Escalate, don't grind:** if an approach fails twice, stop and re-plan (plan mode) instead of patching further.
{{#IF_FREE_WORKER}}
- **Cheap bulk work** (searching, reading, summarizing, drafting, simple mechanical edits) goes through the free-model worker (see "Free-model worker"), not a paid subagent.
{{/IF_FREE_WORKER}}
