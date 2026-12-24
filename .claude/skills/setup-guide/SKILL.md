---
name: setup-guide
description: Guided, tailored install of Angel, this Claude Code setup repo, into the user's own ~/.claude. Use when the user opens this repo, asks to set up / install / apply this configuration, wants to change which parts they use, or wants to undo the last setup run. Interviews them, previews every change, backs up first, then verifies.
---

# Setup guide

You install the parts of this repo the user wants into **their own** `~/.claude`, shaped by their answers. The repo folder is the current working directory (`REPO`). `GUIDE` = `REPO/.claude/skills/setup-guide`. `PY` = whichever of `python`, `python3` runs Python 3.8+ on this machine (on Windows, `python3` may be a Store stub that doesn't work).

Rules for the whole guide:
- **All file changes go through `GUIDE/apply.py`.** Never edit `~/.claude/CLAUDE.md`, `~/.claude/settings.json` or the desktop config by hand; the script merges safely, backs up first, never removes the user's content, and can undo its last run.
- Nothing is applied until the user approves the dry-run plan (step 4).
- `apply.py` always works on the current user's own `~/.claude`; never try to point it at another folder or user. Run it without `--dry-run` once per yes. If a result looks wrong, stop and tell the user; don't retry or "fix" it with another run.
- Never ask for, read aloud, or type keys or tokens. The user saves secrets into files themselves.
- Keep messages short and plain, for someone who may be new to Claude Code. One question round at a time.

## 1. Look at the machine (no questions yet)

Check in one go: OS; `claude --version`; `git --version`; `gh auth status`; `PY --version`; `npx --version`; `docker info` (running?). Windows only: Git Bash at `C:\Program Files\Git\bin\bash.exe`; FreeLLMAPI installed (`Get-AppxPackage *FreeLLMAPI*` in PowerShell) and running (`curl -s -m 2 http://127.0.0.1:31415/`). What the user already has: `~/.claude/CLAUDE.md`, `~/.claude/settings.json`, `~/.claude/skills/*`, `claude mcp list`, whether `~/.claude` is a git repo, and earlier runs of this guide (`~/.claude/backups/setup-guide-*`).

Also run `PY -I GUIDE/test_apply.py`. If it fails, stop and tell the user the installer is broken on their machine (ask them to open an issue with the output); don't continue.

Tell the user in two or three lines what you found and what this repo offers.

## 2. Interview (AskUserQuestion, at most 4 questions per round)

**Round 1**
1. *What would you like to do?* — "Set up Claude Code" / "Change what I set up before" (only if an earlier run exists) / "Undo the last setup run" (only if an earlier run exists). Undo: run `PY -I GUIDE/apply.py --undo --dry-run`, show it, and on a clear yes run it without `--dry-run`; then stop.
2. *Which parts do you want?* (multiSelect; say which need something they lack, e.g. "needs Docker") — Model cost rules (`models`) / Long-term memory, Graphiti (`memory`, needs Docker) / Free-model worker, FreeLLMAPI (`worker`, Windows only) / Skills from this repo (`skills`; only offer it if `REPO/skills/` has at least one skill folder).
3. *Main model?* — `opusplan` (Opus plans, Sonnet executes; recommended) / `sonnet` (cheapest everyday) / `opus` (strongest) / keep current (omit `main_model`).
4. *How should Claude ask before acting?* — keep current (omit) / `default` (asks for most things) / `acceptEdits` (edits files freely, asks for commands) / `auto`.

**Round 2** (only questions that apply)
- *Which skills?* (multiSelect) — each folder in `REPO/skills/`, with the first sentence of its SKILL.md `description`.
- *Extras?* (multiSelect) — Setup self-check (`selfcheck`, recommended) / Private GitHub backup of your setup (`backup`, needs `gh` logged in) / Plugins: `ponytail` (smallest-change coding), `superpowers` (brainstorm → plan → test), `unslop` (UI polish).
- *Worker: hand work off automatically when usage gets high?* — at 50% / at 75% / only when I ask (omit `usage_threshold`).
- *Anything about how you like to work?* — e.g. "Short answers", "Explain like I'm new", "Ask before big changes"; their own words arrive via Other. Each becomes one `style` line.

If an existing skill has the same name as one they picked, ask whether to replace it (`replace_skills`); the old copy goes into the backup.

## 3. Write the answers file

Write `setup-guide-answers.json` in the repo folder (`REPO/setup-guide-answers.json`; it is git-ignored) with the Write tool, as valid JSON:
```json
{"parts": ["models","skills","selfcheck"], "main_model": "sonnet", "subagent_model": "sonnet",
 "permission_mode": "acceptEdits", "usage_threshold": 50, "skills": ["my-skill"],
 "plugins": ["ponytail"], "style": ["Short answers"], "replace_skills": []}
```
Leave out what they didn't choose. `subagent_model` is `sonnet` unless they chose `opus` as main and no cost rules.

## 4. Preview and get a yes

From `REPO`, run `PY -I .claude/skills/setup-guide/apply.py --dry-run`. If it says the answers file is missing or not valid JSON, fix that file and run the dry run again. Show the user its plan and the rules block it prints, plus what they must do themselves (step 5.3). Ask one question: apply this? Without a clear yes, change nothing; if they want changes, update the answers file and preview again.

## 5. Apply

1. Run the same command without `--dry-run`. Tell the user where the backup went and that "undo the last setup run" reverses it.
2. Plugins they chose: `claude plugin marketplace add DietrichGebert/ponytail` (ponytail) or `heydamir/unslop` (unslop), then `claude plugin install ponytail@ponytail` / `unslop@heydamir` / `superpowers@claude-plugins-official`.
3. Parts that need the user:
   - **FreeLLMAPI** (`worker`): install it from the Microsoft Store if missing, open it, create its key there, then the user saves it themselves: `notepad "$HOME\.claude\.freellmapi_token"` (key only, one line). Never ask them to paste it in chat.
   - **Graphiti** (`memory`): needs Docker Desktop. Point them to https://github.com/getzep/graphiti (`mcp_server`, docker compose with FalkorDB), cloned to `~/graphiti`; its LLM key goes in that folder's `.env`, written by the user. Once it runs: `claude mcp add -s user --transport http graphiti http://localhost:8000/mcp/`.
   - **GitHub backup** (`backup`): in `~/.claude`: `git init -b main`, `git config core.autocrlf false`, and write `.git/hooks/pre-commit` (make it executable on macOS/Linux) containing:
     ```sh
     #!/bin/sh
     for p in python3 python; do "$p" -c "" 2>/dev/null && exec "$p" -I "$HOME/.claude/bin/secret-scan.py"; done
     echo "pre-commit: python not found, commit blocked"; exit 1
     ```
     Run `git -C ~/.claude add -A --dry-run` and show the list, so they see exactly what will be uploaded; only files allowed by `~/.claude/.gitignore` appear. Confirm the repo name (default `claude-setup-backup`), then `gh repo create <name> --private`, `git -C ~/.claude remote add origin <url>`, `bash ~/.claude/bin/backup-setup.sh`. Never make it public.
4. The script deletes the answers file after applying. Tell them to restart Claude Code (and the Claude desktop app if the worker was added).

## 6. Verify

If `selfcheck` was chosen: `PY -I "$HOME/.claude/bin/setup-check.py"` (in PowerShell use `$HOME`, not `~`). Parts report PASS, FAIL or SKIP (not installed). Fix FAILs that are yours; for ones that need the user (Docker not running, key missing) say exactly what to do. Finish with a short summary: what's installed, where the backup is, and that they can come back any time ("run the setup guide") to add or remove parts or undo the last run. Re-running with fewer parts removes those rules from the block; scripts, skills and MCP servers stay until they ask you to remove them.
