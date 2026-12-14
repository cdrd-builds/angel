# Claude Setup Guide

A guided installer for [Claude Code](https://claude.com/claude-code). Open this repo in Claude Code and it interviews you, then sets Claude up the way you work: which models to spend money on, how much it should ask before acting, long-term memory, a free-model helper, skills and a private backup of your setup.

Nothing changes until you approve a preview. Everything it changes is backed up first, and one command undoes it.

[![Watch the 30-second demo](media/demo-poster.jpg)](media/demo.mp4)

▶ [Watch the 30-second demo](media/demo.mp4) (MP4, captions on screen)

## Quick start

You need [Claude Code](https://claude.com/claude-code), [Git](https://git-scm.com/downloads) and [Python 3.8+](https://www.python.org/downloads/).

**Windows (PowerShell)**
```powershell
git clone https://github.com/cdrd-builds/claude-setup-guide "$HOME\claude-setup-guide"
```
```powershell
cd "$HOME\claude-setup-guide"; claude
```

**macOS / Linux**
```bash
git clone https://github.com/cdrd-builds/claude-setup-guide ~/claude-setup-guide && cd ~/claude-setup-guide && claude
```

Trust the folder when Claude Code asks, then say hi. Claude offers to start the guide. You can also type "run the setup guide" at any time.

## What happens

1. **Look.** Claude checks what's on your machine (Git, Python, Docker, GitHub CLI) and what you already have in `~/.claude`.
2. **Ask.** Two short rounds of multiple-choice questions: which parts you want, your main model, how much Claude asks before acting, and anything about how you like to work.
3. **Preview.** You see the exact rules and settings that will be added. Nothing is written yet.
4. **Apply.** After your yes, your current files are backed up and the changes are merged in.
5. **Check.** An optional self-check tests each installed part and says what to fix.

## What you can pick

| Part | What it does | Needs |
|---|---|---|
| Model cost rules | Uses the cheapest model that can do each job (e.g. Opus plans, Sonnet executes) and re-plans instead of grinding on failures | — |
| Long-term memory | Claude remembers your preferences and projects across sessions with [Graphiti](https://github.com/getzep/graphiti) | Docker |
| Free-model worker | Sends bulk, low-risk work (search, summaries, drafts) to free models through [FreeLLMAPI](https://apps.microsoft.com/search?query=FreeLLMAPI) | Windows |
| Skills | Any skills in [`skills/`](skills/). None ship yet; fork the repo and add your own | — |
| Self-check | One command that tests your MCP servers, memory and worker | — |
| Private backup | Backs up your setup to a private GitHub repo. A scanner blocks any commit that looks like it holds a secret | [GitHub CLI](https://cli.github.com/) |
| Plugins | [ponytail](https://github.com/DietrichGebert/ponytail) (smallest change that works), superpowers (brainstorm → plan → test), [unslop](https://github.com/heydamir/unslop) (UI polish) | — |

## Safety

- **Your content is kept.** Your own rules in `~/.claude/CLAUDE.md` stay; the guide adds one clearly marked block and replaces only that block on later runs. Settings are merged: nothing you have is removed. Skills you already have are not overwritten unless you say so.
- **Backed up and undoable.** Every file a run touches is copied to `~/.claude/backups/setup-guide-<time>/` first. Say "undo the last setup run", or run:
  ```bash
  python -I .claude/skills/setup-guide/apply.py --undo
  ```
  Run it again to step back further.
- **No keys in chat.** The guide never asks you to paste keys or tokens. You save them into files yourself.
- **Tested.** The installer has a self-test (`python -I .claude/skills/setup-guide/test_apply.py`) that runs in throwaway folders on Windows, macOS and Linux in CI, and again on your machine before the guide changes anything.
- **Readable.** All changes are made by one short script, [`apply.py`](.claude/skills/setup-guide/apply.py). The rules it can add are in [`modules/`](.claude/skills/setup-guide/modules/).

## Remove it

Undo each run as shown above, or delete the marked block from `~/.claude/CLAUDE.md`. Plugins: `claude plugin uninstall <name>`. Then delete this folder.

## FAQ

**Does it work on macOS and Linux?** Yes, except the free-model worker, which needs a Windows app. The guide doesn't offer it there.

**Will it touch my projects?** No. It only writes to `~/.claude` (and, on Windows with the worker, adds one entry to the Claude desktop app's MCP list).

**Can I re-run it?** Yes. Pick different parts and the marked block is rewritten to match.

**Does the backup upload my chats or keys?** No. It uses an allowlist: only your rules, settings, scripts, skills and MCP server names (with every key and token blanked) are uploaded, to a private repo.

## Contributing

Issues and pull requests are welcome. Run the self-test before opening a PR. New rules go in `modules/`, new skills in `skills/`. See [SECURITY.md](SECURITY.md) to report a security problem privately.

## Credits

Builds on [Claude Code](https://claude.com/claude-code), [Graphiti](https://github.com/getzep/graphiti), FreeLLMAPI, [ponytail](https://github.com/DietrichGebert/ponytail), [unslop](https://github.com/heydamir/unslop) and superpowers. Not affiliated with Anthropic or any of these projects.

## License

[MIT](LICENSE)
