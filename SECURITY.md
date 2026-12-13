# Security

This repo changes files in your `~/.claude` folder and can back that folder up to GitHub, so security problems matter.

**Please report them privately**, not in a public issue: use GitHub's "Report a vulnerability" button on the Security tab of this repo.

Especially in scope:
- A way for the guide or `apply.py` to delete or overwrite a user's own content, or to write outside `~/.claude`.
- A way for the backup to upload a key, token or other secret, or anything outside its allowlist.
- Text in this repo that could make Claude act against the user.

Never include real keys or tokens in a report.
