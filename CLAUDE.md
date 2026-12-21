# Interplug

Unified plugin development and skill authoring toolkit — plugin lifecycle, validation, troubleshooting, release guardrails, `mcp-cli`, and skill authoring, TDD pressure testing, and quality auditing for Claude Code plugins.

## Skills

| Skill | What it does |
|-------|-------------|
| `aleph-plugin` | Canonical plugin lifecycle — scaffold, validate, troubleshoot, marketplace release guardrails, and `mcp-cli` |
| `aleph-skill` | Canonical skill authoring — spec-driven creation, TDD pressure testing, Planted-Inversion Test Rule, quality audit, and optional Intermesh manifest validation |
| `plugin` (`create-plugin`) | Deprecated compatibility shim redirecting to `interplug:aleph-plugin` |
| `validate` | Deprecated compatibility shim redirecting to `interplug:aleph-plugin` |
| `troubleshoot` | Deprecated compatibility shim redirecting to `interplug:aleph-plugin` |

## Companion Plugins

- **interdev** — Claude Code reference documentation

## Design Decisions (Do Not Re-Ask)

- Hosts both canonical `aleph-plugin` and `aleph-skill` (absorbed from `interskill`) so plugin authors install one toolkit for plugin structure and skill quality
- Each canonical skill keeps `SKILL.md` (<= 6 KB), `SKILL-compact.md` (<= 2 KB), and `.skill-compact-manifest.json` in sync
- Legacy plugin shims remain registered until callers finish migrating to `interplug:aleph-plugin`
