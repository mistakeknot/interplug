---
name: validate
description: Deprecated compatibility shim redirecting to interplug:aleph-plugin (validate mode).
---

# Validate Plugin Structure (Compatibility Shim)

> **Deprecated:** `interplug:validate` has been consolidated into **`interplug:aleph-plugin`** (`validate` mode). Load and follow `interplug:aleph-plugin` instead.

## Minimal Inline Fallback

Verify `.claude-plugin/plugin.json` JSON and semver, zero skill-dir vs command-stem collisions, `${CLAUDE_PLUGIN_ROOT}` portability, zero hardcoded user paths or secrets, executable hook scripts, and passing structural tests.
