"""Self-check for the Claude Code setup. Run: python -I ~/.claude/bin/setup-check.py [--skip-worker]
Starts each desktop MCP server exactly as claude_desktop_config.json says and does a real
MCP handshake + tools/list, then checks the FreeLLMAPI router, Graphiti and the Haiku worker.
Exit code 0 = all passed."""
import glob, json, os, re, shutil, subprocess, sys, threading, urllib.request, urllib.error

HOME = os.path.expanduser("~")
# Claude desktop keeps its config in one of these places depending on install type and OS.
_cands = [os.path.join(os.environ.get("APPDATA", ""), "Claude", "claude_desktop_config.json"),
          *glob.glob(os.path.join(HOME, "AppData", "Local", "Claude-Data", "*", "claude_desktop_config.json")),
          os.path.join(HOME, "Library", "Application Support", "Claude", "claude_desktop_config.json"),
          os.path.join(HOME, ".config", "Claude", "claude_desktop_config.json")]
DESKTOP_CFG = next((c for c in sorted(_cands, key=lambda c: -os.path.getmtime(c) if os.path.exists(c) else 0) if os.path.exists(c)), None)
TOKEN_FILE = os.path.join(HOME, ".claude", ".freellmapi_token")
WORKER = os.path.join(HOME, ".claude", "bin", "llmapi-worker.sh")
try:
    _settings = json.load(open(os.path.join(HOME, ".claude", "settings.json"), encoding="utf-8"))
except Exception:
    _settings = {}
SKIP = {d.get("serverName") for d in _settings.get("deniedMcpServers", [])}  # blocked on purpose
try:
    USER_MCP = json.load(open(os.path.join(HOME, ".claude.json"), encoding="utf-8")).get("mcpServers", {})
except Exception:
    USER_MCP = {}
INIT = {"jsonrpc": "2.0", "id": 1, "method": "initialize",
        "params": {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "setup-check", "version": "1"}}}
results = []


def skip(name, why):
    print(f"[SKIP] {name} - {why}", flush=True)


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}{' - ' + detail if detail else ''}", flush=True)


def stdio_handshake(cmd, env, timeout=90):
    """Returns (server_name, tool_count) or raises with stderr tail."""
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         env=env, cwd=HOME, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    err = []
    threading.Thread(target=lambda: err.extend(p.stderr), daemon=True).start()
    timer = threading.Timer(timeout, p.kill); timer.start()
    try:
        def send(m): p.stdin.write((json.dumps(m) + "\n").encode()); p.stdin.flush()
        def recv(want_id):
            for line in p.stdout:
                line = line.strip()
                if not line: continue
                try: m = json.loads(line)
                except ValueError: raise RuntimeError(f"non-JSON on stdout (breaks MCP): {line[:120]!r}")
                if m.get("id") == want_id:
                    if "error" in m: raise RuntimeError(m["error"])
                    return m["result"]
            raise RuntimeError("exited/timed out: " + b"".join(err[-5:]).decode(errors="replace")[-400:])
        send(INIT); info = recv(1)["serverInfo"]["name"]
        send({"jsonrpc": "2.0", "method": "notifications/initialized"})
        send({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        return info, len(recv(2)["tools"])
    finally:
        timer.cancel(); p.kill()


def http_post(url, body, headers, timeout=10):
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json",
                                 "Accept": "application/json, text/event-stream", **headers})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r: return r.status, r.read().decode(errors="replace")
    except urllib.error.HTTPError as e: return e.code, e.read().decode(errors="replace")


# 1. Desktop config sanity
servers = {}
if not DESKTOP_CFG:
    skip("desktop MCP servers", "no Claude desktop config found")
else:
  try:
    cfg = json.load(open(DESKTOP_CFG, encoding="utf-8"))
    servers = cfg.get("mcpServers", {})
    raw = open(DESKTOP_CFG, encoding="utf-8").read()
    report("desktop config parses", True, f"{len(servers)} servers")
    report("no FreeLLMAPI key copied into desktop config", not re.search(r"freellmapi-[0-9a-f]{20,}", raw),
           "a stale copy here is what broke it before")
  except Exception as e:
    report("desktop config parses", False, str(e)); servers = {}

# 2. Every desktop MCP server, launched as the app does (the FreeLLMAPI launcher starts the router if down)
for name, s in servers.items():
    if name in SKIP: continue
    env = {**os.environ, **s.get("env", {})}
    for k in [k for k in env if k.startswith(("CLAUDE", "ANTHROPIC"))]: env.pop(k)
    try:
        srv, n = stdio_handshake([s["command"], *s.get("args", [])], env)
        report(f"desktop MCP '{name}' starts", n > 0, f"server={srv}, {n} tools")
    except Exception as e:
        report(f"desktop MCP '{name}' starts", False, str(e)[:300])

# 3. Router + key
if not os.path.exists(TOKEN_FILE):
    skip("FreeLLMAPI", "not set up (no ~/.claude/.freellmapi_token)")
else:
  token = open(TOKEN_FILE, encoding="utf-8").read().strip()
  try:
    code, body = http_post("http://127.0.0.1:31415/mcp", INIT, {"Authorization": "Bearer " + token})
    report("FreeLLMAPI router accepts key", code == 200, f"HTTP {code}" + ("" if code == 200 else " " + body[:120]))
  except Exception as e:
    report("FreeLLMAPI router reachable", False, str(e))

# 4. Graphiti
g = USER_MCP.get("graphiti")
if not g or not g.get("url"):
    skip("Graphiti", "no 'graphiti' HTTP server in ~/.claude.json")
else:
  try:
    code, body = http_post(g["url"].rstrip("/"), INIT, {})
    report("Graphiti MCP reachable", code == 200, f"HTTP {code}")
  except Exception as e:
    report("Graphiti MCP reachable", False, f"{e} (is Docker Desktop running?)")
  failed = os.path.join(HOME, "graphiti", "mcp_server", "failed", "failed_episodes.jsonl")
  report("no unsaved Graphiti memories", not (os.path.exists(failed) and os.path.getsize(failed)))

# 5. Haiku worker end to end
if not (os.path.exists(WORKER) and os.path.exists(TOKEN_FILE)):
    skip("Haiku worker", "llmapi-worker.sh or FreeLLMAPI key not installed")
elif "--skip-worker" not in sys.argv:
    git_bash = r"C:\Program Files\Git\bin\bash.exe"  # not System32\bash.exe, which is WSL
    bash = git_bash if os.path.exists(git_bash) else shutil.which("bash")
    try:
        r = subprocess.run([bash, WORKER, "Reply with exactly: WORKER_OK"],
                           capture_output=True, text=True, timeout=240)
        out = (r.stdout + r.stderr).strip()
        report("llmapi-worker.sh answers via FreeLLMAPI", r.returncode == 0 and "WORKER_OK" in out, out[-200:])
    except Exception as e:
        report("llmapi-worker.sh answers via FreeLLMAPI", False, str(e))

print(f"\n{sum(results)}/{len(results)} checks passed")
if not results: print("Nothing to check yet: no components installed.")
sys.exit(0 if all(results) else 1)
