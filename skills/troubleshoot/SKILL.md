---
name: troubleshoot
description: Deprecated compatibility shim redirecting to interplug:aleph-plugin (troubleshoot mode).
---

# Troubleshoot Plugin Issues (Compatibility Shim)

> **Deprecated:** `interplug:troubleshoot` has been consolidated into **`interplug:aleph-plugin`** (`troubleshoot` mode). Load and follow `interplug:aleph-plugin` instead.

## Minimal Inline Fallback

Check `.claude-plugin/plugin.json` validity, YAML frontmatter `name`/triggers and command collisions, launcher executable bits/env vars via `mcp tools`, and `hooks/hooks.json` syntax.
