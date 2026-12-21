# interplug

Unified plugin development and skill authoring toolkit for Claude Code, Codex, and Kimi Code.

## What this does

interplug brings the full plugin lifecycle and individual skill authoring together under two canonical skills:

- **`aleph-plugin`** — Plugin lifecycle (`create`), structural and portability checks (`validate`), failure diagnostics (`troubleshoot`), marketplace release guardrails, and on-demand MCP server inspection (`mcp-cli`).
- **`aleph-skill`** — Unified skill and slash-command authoring (`create`/`update`), TDD-adapted pressure testing, the Planted-Inversion Test Rule for guardrail tests, quality auditing (`audit`), and optional Intermesh manifest validation.

Thin deprecated compatibility shims (`plugin` / `create-plugin`, `validate`, `troubleshoot`) remain registered for existing callers and redirect to `interplug:aleph-plugin`.

## Installation

First, add the [interagency marketplace](https://github.com/mistakeknot/interagency-marketplace) (one-time setup):

```bash
/plugin marketplace add mistakeknot/interagency-marketplace
```

Then install the plugin:

```bash
/plugin install interplug
```

## Usage

Create, validate, troubleshoot, or publish a plugin (or probe MCP servers):

```
/interplug:aleph-plugin
```

Author, pressure-test, or audit an individual skill or slash command:

```
/interplug:aleph-skill
```

Or ask naturally:

```
"create a plugin for code formatting"
"why isn't my plugin loading?"
"check if my plugin.json is correct"
"create a skill for database migration safety"
"audit the frontmatter and guardrail tests on my skill"
```

## Architecture

```
skills/
  aleph-plugin/
    SKILL.md                                 Unified plugin lifecycle, validation, troubleshooting & mcp-cli
    SKILL-compact.md                         Compact reference (<= 2 KB)
    .skill-compact-manifest.json             SHA-256 freshness manifest for compact parity
    references/
      marketplace-release-guardrails.md      Authenticated checks, UTF-8 JSON, GH006, staged rollout, rollback
      mcp-cli.md                             On-demand MCP server discovery and invocation
  aleph-skill/
    SKILL.md                                 Unified skill authoring, TDD pressure testing & quality audit
    SKILL-compact.md                         Compact reference (<= 2 KB)
    .skill-compact-manifest.json             SHA-256 freshness manifest for compact parity
    references/
      audit-checklist.md                     Structure, invocation, content, anti-patterns, instruction writing
      official-spec.md                       Claude Code skill specification
      skill-structure.md                     Progressive disclosure layout patterns
      recommended-structure.md               Recommended skill anatomy
      testing-skills-with-subagents.md       RED-GREEN-REFACTOR pressure testing with subagents
      be-clear-and-direct.md                 Clear instruction-writing patterns
      executable-code.md                     Deterministic scripts and error-handling guidance
      persuasion-principles.md               Compliance pressure design principles
  plugin/                                    Deprecated shim -> interplug:aleph-plugin (+ legacy references)
  validate/                                  Deprecated shim -> interplug:aleph-plugin
  troubleshoot/                              Deprecated shim -> interplug:aleph-plugin
```

## Ecosystem

- Consolidates plugin lifecycle tooling (`interplug:aleph-plugin`) and skill authoring/auditing (`interplug:aleph-skill`, absorbed from [interskill](https://github.com/mistakeknot/interskill)) into one unified authoring toolkit.
- **[interdev](https://github.com/mistakeknot/interdev)** — companion Claude Code reference documentation.
