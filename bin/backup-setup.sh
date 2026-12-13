#!/usr/bin/env bash
# Backs up your ~/.claude setup to your own private GitHub repo.
# Usage: backup-setup.sh [--if-stale]   (--if-stale: skip if the last backup was under 6h ago)
# What gets tracked is decided by ~/.claude/.gitignore (an allowlist). The git pre-commit hook
# (bin/secret-scan.py) refuses any commit that looks like it holds a secret.
# On failure it writes ~/.claude/.backup-failed, which the SessionStart hook reports.
set -uo pipefail
cd ~/.claude || exit 1
stamp=.backup-last-ok fail=.backup-failed lock=.backup-lock

if [ "${1:-}" = --if-stale ] && [ -f "$stamp" ] && [ -n "$(find "$stamp" -mmin -360 2>/dev/null)" ]; then exit 0; fi
mkdir "$lock" 2>/dev/null || { [ -n "$(find "$lock" -maxdepth 0 -mmin +30 2>/dev/null)" ] && rmdir "$lock" && mkdir "$lock"; } || exit 0
trap 'rmdir "$lock" 2>/dev/null' EXIT

fail() { echo "$(date '+%F %T') $*" > "$fail"; echo "backup failed: $*" >&2; exit 1; }
py=; for p in python3 python; do "$p" -c "" 2>/dev/null && { py=$p; break; }; done
[ -n "$py" ] || fail "python not found"
git remote get-url origin >/dev/null 2>&1 || fail "no GitHub repo connected to ~/.claude yet (finish the setup guide's backup step)"

# MCP server lists live outside ~/.claude; keep a copy with every env/header value and
# every secret-looking argument blanked.
"$py" -I - <<'PY' || fail "could not export MCP server lists"
import glob, json, os, re
home = os.environ.get("HOME") or os.path.expanduser("~")  # same home as the cd above (Python on Windows reads USERPROFILE)
cands = [c for c in [os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude_desktop_config.json"),
         *glob.glob(os.path.join(home, "AppData", "Local", "Claude-Data", "*", "claude_desktop_config.json")),
         os.path.join(home, "Library", "Application Support", "Claude", "claude_desktop_config.json"),
         os.path.join(home, ".config", "Claude", "claude_desktop_config.json")] if os.path.exists(c)]
src = {"user-mcp-servers.json": os.path.join(home, ".claude.json")}
if cands: src["desktop-mcp-servers.json"] = max(cands, key=os.path.getmtime)
secretish = re.compile(r"(?i)bearer|authorization|token|secret|passw|api[-_]?key|[?&](key|sig|auth)=")
os.makedirs("mcp", exist_ok=True)
for out, path in src.items():
    if not os.path.exists(path): continue
    servers = json.load(open(path, encoding="utf-8")).get("mcpServers", {})
    for s in servers.values():
        for field in ("env", "headers"):
            if isinstance(s.get(field), dict):
                s[field] = {k: "<set locally>" for k in s[field]}
        if isinstance(s.get("args"), list):
            s["args"] = ["<set locally>" if isinstance(a, str) and secretish.search(a) else a for a in s["args"]]
        if isinstance(s.get("url"), str) and "?" in s["url"]:
            s["url"] = s["url"].split("?")[0] + "?<set locally>"
    json.dump(servers, open(os.path.join("mcp", out), "w", encoding="utf-8", newline="\n"), indent=2, sort_keys=True)
PY

git add -A || fail "git add failed"
if ! git diff --cached --quiet; then
  git commit -q -m "Backup $(date '+%F %H:%M')" || fail "commit blocked (possible secret, see: git -C ~/.claude commit)"
fi
t=$(command -v timeout || command -v gtimeout || true)  # macOS has no timeout by default
${t:+$t 60} git push -q origin HEAD 2>/dev/null || fail "push failed (offline or GitHub auth)"
rm -f "$fail"; touch "$stamp"
