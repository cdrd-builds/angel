"""Blocks a commit when a staged file holds something that looks like a secret.
Used as the git pre-commit hook of the ~/.claude backup repo.
Usage: python -I secret-scan.py            (scan staged files)
       python -I secret-scan.py FILE...    (scan given files)"""
import re, subprocess, sys

PATTERNS = {
    "Anthropic key/token": r"sk-ant-[A-Za-z0-9_\-]{20,}",
    "FreeLLMAPI key": r"freellmapi-[0-9a-f]{20,}",
    "GitHub token": r"\b(gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,})",
    "Google API key": r"\bAIza[0-9A-Za-z_\-]{35}\b",
    "OpenAI-style key": r"\bsk-(proj-)?[A-Za-z0-9]{32,}\b",
    "Slack token": r"\bxox[abposr]-[A-Za-z0-9\-]{10,}",
    "AWS key id": r"\bAKIA[0-9A-Z]{16}\b",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "JWT": r"\beyJ[A-Za-z0-9_\-]{10,}\.eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
    # key = "long literal" in config/code; placeholders like <...>, ${...}, $VAR, xxx are allowed
    "hard-coded secret": r"""(?i)["']?\b[\w\-]*(api[_\-]?key|secret|token|passw(or)?d|auth)[\w\-]*["']?\s*[:=]\s*["'](?!<|\$|\{|x{4}|your|example|placeholder)[^"'\s]{20,}["']""",
}
RX = {k: re.compile(v) for k, v in PATTERNS.items()}


def scan(path, text):
    hits = []
    for i, line in enumerate(text.splitlines(), 1):
        for name, rx in RX.items():
            if rx.search(line):
                hits.append(f"{path}:{i}: {name}")
    return hits


def main(argv):
    if argv:
        files = {f: open(f, encoding="utf-8", errors="replace").read() for f in argv}
    else:
        names = subprocess.run(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMR",
                                "--ignore-submodules=all", "-z"],
                               capture_output=True, text=True, check=True).stdout.split("\0")
        files = {}
        for n in filter(None, names):
            blob = subprocess.run(["git", "show", f":{n}"], capture_output=True, check=True).stdout
            if b"\0" not in blob[:8000]:  # skip binaries
                files[n] = blob.decode("utf-8", errors="replace")
    hits = [h for f, t in files.items() for h in scan(f, t)]
    for h in hits:
        print("SECRET? " + h, file=sys.stderr)  # never print the value itself
    if hits:
        print(f"Blocked: {len(hits)} possible secret(s). Remove them or add the file to .gitignore.", file=sys.stderr)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
