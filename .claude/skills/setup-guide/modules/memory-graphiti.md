# Long-term memory: Graphiti

The `graphiti` MCP server (local, Docker) is my long-term memory. Its tools may be deferred: load them with ToolSearch ("graphiti") when needed.

- **Session start:** search Graphiti on the first message only when the request is about me, my preferences, my projects or earlier work: one `search_memory_facts` (max_facts 10). Use what comes back without reciting it. Skip it for quick questions and one-off tasks.
- **Save as you go** with `add_memory` (one short, self-contained episode, clear `name`): my preferences, decisions, corrections to how you work, project facts, tools I use. Never secrets, keys or passwords, and nothing I say not to remember.
- When something I say contradicts a saved fact, save the new version.
- If the server is unreachable (Docker not running), say so once and carry on without it.
- Don't save the same thing twice; batch related facts into one episode.
