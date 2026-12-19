---
name: aleph-plugin
description: Plugin lifecycle (create, validate, troubleshoot, publish) and on-demand mcp-cli probing; supersedes interplug:{plugin,validate,troubleshoot} and interdev:mcp-cli.
---

# Aleph Plugin (Compact)

Four modes (for skill authoring/audit, use `interskill:aleph-skill`):
1. **`create`:** Scaffold `.claude-plugin/plugin.json`, `skills/`, `hooks/`, `tests/structural/`; release via `ic publish <ver> --scoped` + `validate-marketplace.py --check-sources --require-visible`. Refs: `../plugin/references/{plugin-structure,common-patterns,polyglot-hooks}.md`.
2. **`validate`:** Verify JSON manifest, zero skill-dir vs command-stem collisions, `${CLAUDE_PLUGIN_ROOT}` portability, zero machine paths/secrets, executable hooks (`bash -n`), and passing structural tests.
3. **`troubleshoot`:** Check manifest JSON, frontmatter `name`/triggers, command collisions, launcher `chmod +x` + env, and `hooks.json` (`../plugin/references/troubleshooting.md`).
4. **`mcp-cli`:** Probe servers on demand via `mcp tools|resources|prompts|call <server-command>` ([references/mcp-cli.md](references/mcp-cli.md)).

Supersedes `interplug:{plugin,validate,troubleshoot}` and `interdev:{mcp-cli,working-with-claude-code}`.
