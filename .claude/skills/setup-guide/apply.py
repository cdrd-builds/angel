"""Applies the setup guide's answers to a user's ~/.claude. All writes of the guide go through here.

  python -I apply.py --dry-run                 # show the plan, write nothing
  python -I apply.py                           # back up, apply, then delete the answers file
  (answers are read from setup-guide-answers.json in the repo folder, or from a path given first)
  python -I apply.py --undo [--dry-run]        # put back what the last run changed

answers.json keys (all optional):
  parts: subset of ["models","memory","worker","skills","selfcheck","backup"]
  main_model: "opusplan"|"sonnet"|"opus"     subagent_model: "sonnet"|"opus"
  permission_mode: "default"|"acceptEdits"|"auto"     usage_threshold: 50|75
  skills: [names from REPO/skills]   plugins: subset of ["ponytail","superpowers","unslop"]
  style: ["one preference per line", ...]   replace_skills: [names allowed to overwrite]

Guarantees: existing content is never removed. CLAUDE.md gets one marked block (replaced on
re-run, never duplicated); settings.json is deep-merged (lists only gain items); existing skills
are not overwritten unless listed in replace_skills; every file it touches is copied to
~/.claude/backups/setup-guide-<timestamp>/ first, and --undo restores them."""
import argparse, datetime, glob, json, os, re, shutil, sys

GUIDE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(GUIDE, "..", "..", ".."))
ANSWERS = os.path.join(REPO, "setup-guide-answers.json")
START, END = "<!-- setup-guide:start -->", "<!-- setup-guide:end -->"
PARTS = {"models", "memory", "worker", "skills", "selfcheck", "backup"}
MODELS, MODES = {"opusplan", "sonnet", "opus"}, {"default", "acceptEdits", "auto"}
PLUGINS = {"ponytail": ("ponytail@ponytail", "ponytail", "DietrichGebert/ponytail"),
           "unslop": ("unslop@heydamir", "heydamir", "heydamir/unslop"),
           "superpowers": ("superpowers@claude-plugins-official", None, None)}
GRAPHITI_HOOK = ('f=$HOME/graphiti/mcp_server/failed/failed_episodes.jsonl; [ -s "$f" ] && echo "Graphiti: $(wc -l < "$f") '
                 'memories failed to save and are waiting in $f. Re-save each line with add_memory, then delete the file." || true')
BACKUP_HOOK = ('(bash ~/.claude/bin/backup-setup.sh --if-stale </dev/null >/dev/null 2>&1 &); f=~/.claude/.backup-failed; '
               '[ -f "$f" ] && echo "Setup backup to GitHub failed: $(cat "$f"). Tell the user once; rerun: bash ~/.claude/bin/backup-setup.sh" || true')
BIN = {"selfcheck": ["setup-check.py"], "worker": ["llmapi-worker.sh", "freellmapi-mcp.cmd"],
       "backup": ["backup-setup.sh", "secret-scan.py"]}
BACKUP_TEMPLATES = {".gitignore": "backup.gitignore", ".gitattributes": "backup.gitattributes"}
SKIP_DIRS = {".venv", "node_modules", "__pycache__", ".git"}
SKIP_EXT = {".mp4", ".mov", ".webm", ".wav", ".mp3", ".pyc"}
LABELS = {"opusplan": "Opus plans, Sonnet executes", "sonnet": "Sonnet", "opus": "Opus"}


def render(tmpl, vals, flags):
    for name, on in flags.items():
        tmpl = re.sub(r"\{\{#IF_%s\}\}\n?(.*?)\{\{/IF_%s\}\}\n?" % (name, name), (lambda m: m.group(1)) if on else "", tmpl, flags=re.S)
    for k, v in vals.items():
        tmpl = tmpl.replace("{{%s}}" % k, str(v))
    return "\n".join(l for l in tmpl.splitlines() if "{{" not in l).strip() + "\n"


def build_block(a):
    parts, mods = set(a.get("parts", [])), []
    main = a.get("main_model") or "opusplan"
    vals = {"MAIN_MODEL": main, "MAIN_MODEL_LABEL": LABELS.get(main, main),
            "SUBAGENT_MODEL": a.get("subagent_model") or "sonnet",
            "USAGE_THRESHOLD": a.get("usage_threshold") or 50,
            # style lines are the user's own words: one line each, and they can't fake the block markers
            "STYLE_LINES": "\n".join("- " + " ".join(s.split()).replace("<!--", "").replace("-->", "")
                                     for s in a.get("style", []) if s.strip())}
    flags = {"FREE_WORKER": "worker" in parts, "USAGE_RULE": "worker" in parts and bool(a.get("usage_threshold"))}
    order = [("models", "models.md"), ("memory", "memory-graphiti.md"), ("worker", "free-worker.md"), ("selfcheck", "self-check.md")]
    for part, f in order:
        if part in parts:
            mods.append(render(open(os.path.join(GUIDE, "modules", f), encoding="utf-8").read(), vals, flags))
    if vals["STYLE_LINES"]:
        mods.append(render(open(os.path.join(GUIDE, "modules", "style.md"), encoding="utf-8").read(), vals, flags))
    return (START + "\n" + "\n".join(mods) + END + "\n") if mods else ""


def merge_claude_md(old, block):
    if START in old and END in old:
        pre, rest = old.split(START, 1)
        post = rest.split(END, 1)[1].lstrip("\n")
        return pre + block + (("\n" + post) if post else "") if block else pre.rstrip("\n") + ("\n\n" + post if post else "\n")
    if not block:
        return old
    return (old.rstrip("\n") + "\n\n" if old.strip() else "") + block


def deep_merge(base, add):
    """Dicts merge recursively, lists gain missing items, scalars from `add` win."""
    out = dict(base)
    for k, v in add.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        elif isinstance(v, list) and isinstance(out.get(k), list):
            out[k] = out[k] + [x for x in v if x not in out[k]]
        else:
            out[k] = v
    return out


def settings_patch(a):
    parts, p = set(a.get("parts", [])), {}
    if a.get("main_model"): p["model"] = a["main_model"]
    if a.get("permission_mode"): p.setdefault("permissions", {})["defaultMode"] = a["permission_mode"]
    if "models" in parts: p.setdefault("env", {})["CLAUDE_CODE_SUBAGENT_MODEL"] = a.get("subagent_model") or "sonnet"
    hooks = ([GRAPHITI_HOOK] if "memory" in parts else []) + ([BACKUP_HOOK] if "backup" in parts else [])
    if hooks: p["hooks"] = {"SessionStart": [{"hooks": [{"type": "command", "command": h}]} for h in hooks]}
    for name in a.get("plugins", []):
        pid, mk, src = PLUGINS[name]
        p.setdefault("enabledPlugins", {})[pid] = True
        if mk: p.setdefault("extraKnownMarketplaces", {})[mk] = {"source": {"source": "github", "repo": src}}
    return p


def merge_settings(old, patch):
    hooks = patch.pop("hooks", {})
    new = deep_merge(old, patch)
    for event, entries in hooks.items():  # add a hook only if no existing hook runs the same command
        have = {h.get("command") for e in new.get("hooks", {}).get(event, []) for h in e.get("hooks", [])}
        add = [e for e in entries if any(h["command"] not in have for h in e["hooks"])]
        if add: new.setdefault("hooks", {}).setdefault(event, []).extend(add)
    return new


def desktop_config(home):
    c = [os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude_desktop_config.json"),
         *glob.glob(os.path.join(home, "AppData", "Local", "Claude-Data", "*", "claude_desktop_config.json"))]
    c = [x for x in c if os.path.exists(x) and x.startswith(home)]
    return max(c, key=os.path.getmtime) if c else None


def copy_tree(src, dst):
    for root, dirs, files in os.walk(src):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for f in files:
            if os.path.splitext(f)[1].lower() in SKIP_EXT: continue
            rel = os.path.relpath(os.path.join(root, f), src)
            os.makedirs(os.path.dirname(os.path.join(dst, rel)), exist_ok=True)
            shutil.copy2(os.path.join(root, f), os.path.join(dst, rel))


def remove(path):
    if os.path.isdir(path): shutil.rmtree(path)
    elif os.path.exists(path): os.remove(path)


def undo(cdir, dry):
    bdirs = sorted(d for d in glob.glob(os.path.join(cdir, "backups", "setup-guide-*"))
                   if not d.endswith("-undone") and os.path.exists(os.path.join(d, "manifest.json")))
    if not bdirs:
        print("Nothing to undo: no setup-guide backup found."); return 1
    bdir = bdirs[-1]
    m = json.load(open(os.path.join(bdir, "manifest.json"), encoding="utf-8"))
    print(f"Undo the run from {os.path.basename(bdir)}:")
    for path in m["restore"]: print(f"  put back {path}")
    for path in m["created"]: print(f"  remove {path} (added by that run)")
    if dry:
        print("Dry run: nothing written."); return 0
    for path, saved in m["restore"].items():
        remove(path)
        src = os.path.join(bdir, saved)
        if os.path.isdir(src): shutil.copytree(src, path)
        else: shutil.copy2(src, path)
    for path in m["created"]:
        remove(path)
        parent = os.path.dirname(path)  # drop bin/ or skills/ if that run made them and they're now empty
        if parent != cdir and os.path.isdir(parent) and not os.listdir(parent): os.rmdir(parent)
    os.rename(bdir, bdir + "-undone")
    print("Undone. Restart Claude Code to load the restored settings.")
    return 0


def main(argv=None, home=None):
    """`home` is for the tests only; on the command line the home folder is always the current user's."""
    ap = argparse.ArgumentParser()
    ap.add_argument("answers", nargs="?")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--undo", action="store_true")
    o = ap.parse_args(argv)
    home = os.path.abspath(home or os.path.expanduser("~")); cdir = os.path.join(home, ".claude")
    if os.path.abspath(REPO) == os.path.abspath(cdir):
        sys.exit("Run this from a clone of the repo, not from ~/.claude itself.")
    if o.undo:
        return undo(cdir, o.dry_run)

    path = o.answers or ANSWERS
    try:
        a = json.load(open(path, encoding="utf-8-sig"))
    except FileNotFoundError:
        sys.exit(f"Answers file not found: {path}")
    except ValueError as e:
        sys.exit(f"Answers file is not valid JSON ({e}): {path}")
    if not isinstance(a, dict): sys.exit("answers.json must be a JSON object")
    bad = (set(a.get("parts", [])) - PARTS) | (set(a.get("plugins", [])) - set(PLUGINS))
    for key, ok in (("main_model", MODELS), ("subagent_model", MODELS - {"opusplan"}), ("permission_mode", MODES)):
        if a.get(key) and a[key] not in ok: bad.add(a[key])
    if a.get("usage_threshold") not in (None, 50, 75): bad.add(str(a["usage_threshold"]))
    if bad: sys.exit(f"Unknown values in answers: {sorted(bad)}")
    block, patch = build_block(a), settings_patch(a)

    md_path, st_path = os.path.join(cdir, "CLAUDE.md"), os.path.join(cdir, "settings.json")
    old_md = open(md_path, encoding="utf-8").read() if os.path.exists(md_path) else ""
    old_st = json.load(open(st_path, encoding="utf-8")) if os.path.exists(st_path) else {}
    md = merge_claude_md(old_md, block)
    st = merge_settings(old_st, json.loads(json.dumps(patch)))
    parts = set(a.get("parts", []))
    bins = [f for part in BIN if part in parts for f in BIN[part] if not (f.endswith(".cmd") and os.name != "nt")]
    extras = [f for f in BACKUP_TEMPLATES if "backup" in parts and not os.path.exists(os.path.join(cdir, f))]
    skills, conflicts = [], []
    for s in (a.get("skills", []) if "skills" in parts else []):
        if not re.fullmatch(r"[A-Za-z0-9._-]+", s) or s.startswith(".") or not os.path.isdir(os.path.join(REPO, "skills", s)):
            sys.exit(f"No such skill in repo: {s}")
        if os.path.exists(os.path.join(cdir, "skills", s)) and s not in a.get("replace_skills", []):
            conflicts.append(s)
        else:
            skills.append(s)
    dcfg = desktop_config(home) if ("worker" in parts and os.name == "nt") else None
    dcfg_add = False
    if dcfg:
        dj = json.load(open(dcfg, encoding="utf-8"))
        dcfg_add = "FreeLLMAPI" not in dj.get("mcpServers", {})

    print("Plan:")
    print(f"  CLAUDE.md: {'add/replace setup-guide block' if block else ('remove setup-guide block' if START in old_md else 'no change')}")
    changed = sorted(k for k in st if st.get(k) != old_st.get(k))
    print(f"  settings.json keys changed: {changed or 'none'} (nothing removed)")
    print(f"  bin/: {bins + extras or 'none'}")
    print(f"  skills/: {skills or 'none'}" + (f"  (already installed, kept as is: {conflicts})" if conflicts else ""))
    if dcfg_add: print(f"  desktop config: add FreeLLMAPI MCP server ({dcfg})")
    if block: print("\n" + block)
    if o.dry_run:
        print("Dry run: nothing written."); return 0

    # back up every path this run writes; remember the ones it creates, so --undo can reverse it
    targets = [md_path, st_path] + [os.path.join(cdir, "bin", f) for f in bins] + [os.path.join(cdir, f) for f in extras] \
        + [os.path.join(cdir, "skills", s) for s in skills] + ([dcfg] if dcfg_add else [])
    ts = datetime.datetime.now().strftime("%Y-%m-%d-%H%M%S-%f")
    os.makedirs(os.path.join(cdir, "backups"), exist_ok=True)
    for n in range(1, 100):  # two quick runs can share a timestamp on Windows' coarse clock
        bdir = os.path.join(cdir, "backups", f"setup-guide-{ts}" + (f"-{n:02d}" if n > 1 else ""))
        try: os.mkdir(bdir); break
        except FileExistsError: continue
    manifest = {"restore": {}, "created": []}
    for i, t in enumerate(targets):
        if os.path.exists(t):
            saved = f"{i}-{os.path.basename(t)}"
            (shutil.copytree if os.path.isdir(t) else shutil.copy2)(t, os.path.join(bdir, saved))
            manifest["restore"][t] = saved
        else:
            manifest["created"].append(t)
    json.dump(manifest, open(os.path.join(bdir, "manifest.json"), "w", encoding="utf-8"), indent=2)

    open(md_path, "w", encoding="utf-8", newline="\n").write(md)
    open(st_path, "w", encoding="utf-8", newline="\n").write(json.dumps(st, indent=2, ensure_ascii=False) + "\n")
    json.load(open(st_path, encoding="utf-8"))
    os.makedirs(os.path.join(cdir, "bin"), exist_ok=True)
    for f in bins:
        shutil.copy2(os.path.join(REPO, "bin", f), os.path.join(cdir, "bin", f))
    for f in extras:
        shutil.copy2(os.path.join(REPO, "templates", BACKUP_TEMPLATES[f]), os.path.join(cdir, f))
    for s in skills:
        remove(os.path.join(cdir, "skills", s))  # a replaced skill gets a clean copy; the old one is in the backup
        copy_tree(os.path.join(REPO, "skills", s), os.path.join(cdir, "skills", s))
    if dcfg_add:
        dj.setdefault("mcpServers", {})["FreeLLMAPI"] = {"command": "cmd.exe", "args": ["/c", os.path.join(cdir, "bin", "freellmapi-mcp.cmd")], "env": {}}
        open(dcfg, "w", encoding="utf-8").write(json.dumps(dj, indent=2))
        json.load(open(dcfg, encoding="utf-8"))
    if path == ANSWERS: os.remove(path)
    print(f"Applied. Backup of the previous files: {bdir}\nTo reverse this run: python -I \"{os.path.join(GUIDE, 'apply.py')}\" --undo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
