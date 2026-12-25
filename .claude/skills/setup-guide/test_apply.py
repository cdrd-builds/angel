"""Self-test for apply.py. Run: python -I test_apply.py   (uses throwaway home folders only)"""
import contextlib, io, json, os, shutil, subprocess, sys, tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import apply  # noqa: E402

failures = []


def check(name, cond):
    print(("ok   " if cond else "FAIL ") + name)
    if not cond: failures.append(name)


def run(home, answers=None, *flags):
    args = [*flags]
    if answers is not None:
        p = os.path.join(home, "answers.json"); json.dump(answers, open(p, "w")); args.insert(0, p)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = apply.main(args, home=home)
    return rc, out.getvalue()


def rejected(home, answers):
    try:
        run(home, answers)
    except SystemExit as e:
        return "Unknown" in str(e) or "No such skill" in str(e)
    return False


def read(home, *p):
    return open(os.path.join(home, ".claude", *p), encoding="utf-8").read()


def settings(home):
    return json.loads(read(home, "settings.json"))


def snapshot(root):
    """Every file under root with its content, to prove a run left no trace."""
    out = {}
    for r, _, fs in os.walk(root):
        for f in fs:
            p = os.path.join(r, f)
            if os.sep + "backups" + os.sep not in p and not p.endswith("answers.json"):
                out[os.path.relpath(p, root)] = open(p, "rb").read()
    return out


check("settings lists gain items, keep order, no duplicates",
      apply.deep_merge({"a": [1, 3], "d": {"x": 1}}, {"a": [3, 2], "d": {"y": 2}}) == {"a": [1, 3, 2], "d": {"x": 1, "y": 2}})

# the backup's secret check: a skill that is its own git repo must not crash it or hide a real secret
with tempfile.TemporaryDirectory() as g:
    def git(*a): subprocess.run(["git", "-C", g, *a], check=True, capture_output=True)
    def scan(): return subprocess.run([sys.executable, "-I", os.path.join(apply.REPO, "bin", "secret-scan.py")], cwd=g, capture_output=True, text=True)
    git("init"); git("init", "nested")
    git("-C", "nested", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c", "commit.gpgsign=false", "commit", "--allow-empty", "-m", "x")
    git("add", "-A")
    check("secret check skips a nested git repo", scan().returncode == 0)
    open(os.path.join(g, "bad.txt"), "w").write("ghp_" + "a" * 36)
    git("add", "bad.txt")
    check("secret check still blocks a token next to it", "bad.txt:1: GitHub token" in scan().stderr)

tmp = tempfile.mkdtemp(prefix="setup-guide-test-")
# a copy of the repo with one sample skill, so the tests don't depend on which skills ship
repo = os.path.join(tmp, "repo")
for d in ("bin", "templates"): shutil.copytree(os.path.join(apply.REPO, d), os.path.join(repo, d))
skill = "sample-skill"
os.makedirs(os.path.join(repo, "skills", skill, ".venv"))
open(os.path.join(repo, "skills", skill, "SKILL.md"), "w").write("---\nname: sample-skill\ndescription: test\n---\n")
open(os.path.join(repo, "skills", skill, ".venv", "big.bin"), "w").write("x")
apply.REPO = repo
apply.ANSWERS = os.path.join(repo, "setup-guide-answers.json")
try:
    # --- existing user with their own rules, settings, hook and a customised copy of the skill
    home = os.path.join(tmp, "existing"); c = os.path.join(home, ".claude")
    os.makedirs(os.path.join(c, "skills", skill))
    open(os.path.join(c, "CLAUDE.md"), "w").write("# My own rules\n- Use British spelling.\n")
    json.dump({"theme": "dark", "permissions": {"allow": ["Bash(npm test)"], "defaultMode": "default"},
               "hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo mine"}]}]}},
              open(os.path.join(c, "settings.json"), "w"))
    open(os.path.join(c, "skills", skill, "custom.txt"), "w").write("my edits")
    before = snapshot(home)

    ans = {"parts": ["models", "skills", "selfcheck"], "main_model": "sonnet",
           "permission_mode": "acceptEdits", "skills": [skill], "style": ["Short answers", "  "]}
    rc, out = run(home, ans, "--dry-run")
    check("dry run writes nothing", snapshot(home) == before and not os.path.exists(os.path.join(c, "backups")) and "Dry run" in out)

    rc, out = run(home, ans)
    md, st = read(home, "CLAUDE.md"), settings(home)
    check("user's own rules kept", "Use British spelling." in md)
    check("one guide block", md.count(apply.START) == 1 and md.count(apply.END) == 1)
    check("chosen model and style in rules", "`sonnet`" in md and "- Short answers" in md and "-   \n" not in md)
    check("unchosen parts absent", "Graphiti" not in md and "FreeLLMAPI" not in md and "free-model worker" not in md)
    check("no leftover placeholders", "{{" not in md)
    check("existing settings kept", st["permissions"]["allow"] == ["Bash(npm test)"] and st["theme"] == "dark")
    check("answers applied", st["model"] == "sonnet" and st["permissions"]["defaultMode"] == "acceptEdits"
          and st["env"]["CLAUDE_CODE_SUBAGENT_MODEL"] == "sonnet")
    cmds = [h["command"] for e in st["hooks"]["SessionStart"] for h in e["hooks"]]
    check("existing hook kept, no repo hook copied", cmds == ["echo mine"])
    check("only chosen scripts copied", sorted(os.listdir(os.path.join(c, "bin"))) == ["setup-check.py"])
    check("existing skill not overwritten", os.listdir(os.path.join(c, "skills", skill)) == ["custom.txt"] and "kept as is" in out)
    check("undo hint printed", "--undo" in out)

    # --- replacing the skill when asked, then undo restores the customised copy
    run(home, dict(ans, replace_skills=[skill]))
    check("replace_skills gives a clean copy", os.path.exists(os.path.join(c, "skills", skill, "SKILL.md"))
          and not os.path.exists(os.path.join(c, "skills", skill, "custom.txt")))
    run(home, None, "--undo")
    check("undo restores replaced skill", os.listdir(os.path.join(c, "skills", skill)) == ["custom.txt"])

    # --- re-runs: block replaced, hooks/plugins added once
    ans2 = {"parts": ["models", "memory"], "main_model": "opusplan", "plugins": ["ponytail", "superpowers"]}
    run(home, ans2); run(home, ans2)
    md, st = read(home, "CLAUDE.md"), settings(home)
    check("re-run replaces block, no duplicate", md.count(apply.START) == 1 and "Graphiti" in md and "Short answers" not in md)
    check("user rules still kept after re-runs", "Use British spelling." in md)
    cmds = [h["command"] for e in st["hooks"]["SessionStart"] for h in e["hooks"]]
    check("graphiti hook added once", cmds.count(apply.GRAPHITI_HOOK) == 1 and "echo mine" in cmds)
    check("plugins merged", st["enabledPlugins"] == {"ponytail@ponytail": True, "superpowers@claude-plugins-official": True}
          and st["extraKnownMarketplaces"]["ponytail"]["source"]["repo"] == "DietrichGebert/ponytail")
    check("permission still kept", st["permissions"]["allow"] == ["Bash(npm test)"])

    # --- removing every part removes only the block
    run(home, {"parts": []})
    check("empty answers remove block, keep user rules", apply.START not in read(home, "CLAUDE.md")
          and read(home, "CLAUDE.md").strip() == before[os.path.join(".claude", "CLAUDE.md")].decode().replace("\r\n", "\n").strip())

    # --- undoing every run, newest first, gets back exactly the original files
    while run(home, None, "--undo")[0] == 0: pass
    check("undo all runs restores the original state", snapshot(home) == before)
    check("undo with nothing left says so", "Nothing to undo" in run(home, None, "--undo")[1])

    # --- brand-new user with nothing
    home = os.path.join(tmp, "fresh"); os.makedirs(home)
    rc, out = run(home, {"parts": ["models", "worker", "backup", "selfcheck", "skills"], "skills": [skill], "usage_threshold": 75})
    md, st = read(home, "CLAUDE.md"), settings(home)
    check("fresh install works", rc == 0 and md.startswith(apply.START) and "75%" in md)
    check("worker rule present when chosen", "Free-model worker" in md and "Cheap bulk work" in md)
    want = {"setup-check.py", "llmapi-worker.sh", "backup-setup.sh", "secret-scan.py"} | ({"freellmapi-mcp.cmd"} if os.name == "nt" else set())
    check("scripts for chosen parts copied", set(os.listdir(os.path.join(home, ".claude", "bin"))) == want)
    gi = read(home, ".gitignore")
    check("backup allowlist from template", gi.startswith("# Allowlist") and "!/CLAUDE.md" in gi and ".env" in gi)
    cmds = [h["command"] for e in st.get("hooks", {}).get("SessionStart", []) for h in e["hooks"]]
    check("backup hook added", cmds == [apply.BACKUP_HOOK])
    check("new skill copied without .venv", os.path.exists(os.path.join(home, ".claude", "skills", skill, "SKILL.md"))
          and not os.path.exists(os.path.join(home, ".claude", "skills", skill, ".venv")))
    check("real desktop config never touched from a test home", "desktop config" not in out)
    run(home, None, "--undo")
    check("undo of a fresh install leaves only backups", os.listdir(os.path.join(home, ".claude")) == ["backups"])

    # --- bad input is refused before anything is written
    home = os.path.join(tmp, "bad"); os.makedirs(home)
    check("unknown part rejected", rejected(home, {"parts": ["nonsense"]}))
    check("unknown model rejected", rejected(home, {"main_model": "gpt-5"}))
    check("unknown permission mode rejected", rejected(home, {"permission_mode": "bypassPermissions"}))
    check("bad threshold rejected", rejected(home, {"usage_threshold": 5}))
    check("path-like skill name rejected", rejected(home, {"parts": ["skills"], "skills": ["../../bin"]}))
    check("missing skill rejected", rejected(home, {"parts": ["skills"], "skills": ["does-not-exist"]}))
    check("nothing written for bad input", not os.path.exists(os.path.join(home, ".claude")))
    _, out = run(home, {"parts": ["models"], "style": ["fine <!-- setup-guide:end --> trick"]})
    md = read(home, "CLAUDE.md")
    check("style text can't fake block markers", md.count(apply.END) == 1 and md.count(apply.START) == 1)
    try:
        with contextlib.redirect_stderr(io.StringIO()):
            apply.main(["x.json", "--home", tmp])
        check("--home is not a command-line option", False)
    except SystemExit as e:
        check("--home is not a command-line option", e.code == 2)
    bad_json = os.path.join(tmp, "bad.json"); open(bad_json, "w").write("{parts: [models]}")
    for f, msg in ((bad_json, "not valid JSON"), (os.path.join(tmp, "missing.json"), "not found")):
        try:
            apply.main([f], home=os.path.join(tmp, "bad")); check(f"clear error when answers {msg}", False)
        except SystemExit as e:
            check(f"clear error when answers {msg}", msg in str(e))
    # default answers file in the repo folder: used, then removed after applying (kept after a dry run)
    open(apply.ANSWERS, "w", encoding="utf-8-sig").write(json.dumps({"parts": ["models"]}))
    h = os.path.join(tmp, "default"); os.makedirs(h)
    with contextlib.redirect_stdout(io.StringIO()):
        apply.main(["--dry-run"], home=h); kept = os.path.exists(apply.ANSWERS)
        apply.main([], home=h)
    check("default answers file used, kept on dry run, removed after apply",
          kept and not os.path.exists(apply.ANSWERS) and apply.START in read(h, "CLAUDE.md"))
finally:
    shutil.rmtree(tmp, ignore_errors=True)

print(f"\n{'ALL PASSED' if not failures else str(len(failures)) + ' FAILED'}")
sys.exit(1 if failures else 0)
