---
name: aleph-plugin
description: Unified plugin development lifecycle — scaffold, validate, troubleshoot, publish (independent CI / validate-marketplace / ic publish / local HTTP MCP proxy), and invoke MCP servers via mcp-cli; supersedes interplug:{plugin,validate,troubleshoot} and interdev:{mcp-cli,working-with-claude-code}.
---

# Aleph Plugin — Lifecycle, Validation, Troubleshooting & MCP CLI

Create, validate, debug, and publish Claude Code / Codex / Kimi plugins across the Sylveste ecosystem, and probe MCP servers on demand via `mcp` CLI.

> **Skill authoring boundary:** For authoring or auditing individual skills/commands, use **`interskill:aleph-skill`**.

## Mode Selection

| Mode | Purpose | Lazy References |
|---|---|---|
| **`create`** (default) | Plan, scaffold, test, and publish a plugin | [plugin-structure.md](../plugin/references/plugin-structure.md), [common-patterns.md](../plugin/references/common-patterns.md), [polyglot-hooks.md](../plugin/references/polyglot-hooks.md), [marketplace-release-guardrails.md](references/marketplace-release-guardrails.md) |
| **`validate`** | Pre-PR / pre-release structural, manifest, portability, and marketplace pin audit | Inline checklist + `GITHUB_TOKEN="$(gh auth token)" validate-marketplace.py --check-sources --require-visible` |
| **`troubleshoot`** | Diagnose plugin not loading, skill not triggering, command collision, MCP or hook failures | [troubleshooting.md](../plugin/references/troubleshooting.md) |
| **`mcp-cli`** | Discover tools/resources/prompts and make one-off MCP calls without permanent config | [references/mcp-cli.md](references/mcp-cli.md) |

## Mode 1: `create` & Publishing Pipeline

1. **Plan & scaffold:** Pick the minimal pattern (skill-only, hooks, commands, or MCP server) per [common-patterns.md](../plugin/references/common-patterns.md). Create `.claude-plugin/plugin.json` (plus `kimi.plugin.json` when multi-host), `skills/`, `commands/`, `hooks/`, `tests/structural/`.
2. **CI & onboarding:** Wire reproducible baseline checks and onboard through independent CI rather than adding new GitHub Actions dependencies for Linux automation.
3. **Release & marketplace:** Bump versions atomically with `ic publish <exact-version> --scoped` (never unscoped `ic publish` or bare `scripts/bump-version.sh`, which prune prior cached versions and break `<60s` rollback), verify sources with `GITHUB_TOKEN`, and preserve local HTTP MCP proxy rewrites. Follow [references/marketplace-release-guardrails.md](references/marketplace-release-guardrails.md):
   - **Authenticated source verification:** Pass `GITHUB_TOKEN="$(gh auth token)"` to `validate-marketplace.py --check-sources --require-visible` so unauthenticated GitHub API rate limits do not cause false unresolved errors.
   - **UTF-8 JSON edits:** Always serialize `marketplace.json` with `ensure_ascii=False` (`indent=2` + trailing newline) so Unicode arrows/em-dashes (`→`, `—`) are never escaped into noisy multi-line diffs.
   - **Protected-branch `GH006` race recovery:** If a marketplace push fails because a required check (e.g., `structural`) is still running, wait for check-runs to reach `completed:success`, then push, unlock, and resync — **never** bypass with `--admin`.
   - **Staged rollout & version agreement:** Publish canonical host plugins and verify live cache **before** dependent shim plugins; verify binary/manifest version agreement (e.g., Go `var version` vs `plugin.json`).
   - **Reversible backup & MCP overrides:** Snapshot `installed_plugins.json` and local HTTP MCP proxy overrides before cache updates, keep prior cache dirs intact for `<60s` rollback, then re-apply and SHA-256 verify overrides after updating.

## Mode 2: `validate` (Report PASS / WARN / FAIL)

Check every item before opening a PR or releasing:
- **Manifest:** `.claude-plugin/plugin.json` valid JSON (`jq .`), lowercase hyphenated `name`, semver `version`, accurate `description`; no extra non-manifest files inside `.claude-plugin/`.
- **Layout & zero collisions:** Skills live under `skills/<name>/SKILL.md` (not inside `.claude-plugin/`); every skill dir is listed in `plugin.json` `skills` (no orphans); no skill directory basename collides with any `commands/<stem>.md` stem in the same plugin (shared names cause ambiguous host routing).
- **Portability & public hygiene:** All plugin paths use `${CLAUDE_PLUGIN_ROOT}` and relative paths start with `./`. Scan `.claude-plugin/`, `hooks/`, `skills/` for hardcoded machine paths (absolute user-home or root paths), private hostnames, or leaked tokens.
- **Executable scripts & tests:** Hook/launcher scripts are `chmod +x`, pass `bash -n`, and structural + unit tests pass cleanly.

## Mode 3: `troubleshoot` (Symptom Router)

| Symptom | First Checks |
|---|---|
| Plugin absent from `/plugin list` | Validate `.claude-plugin/plugin.json` JSON, check portable paths, restart host |
| Skill ignored / not triggering | Verify YAML `---` frontmatter (`name` matches dir, trigger-rich `description`), check for command stem collision |
| `/command` missing | Verify `commands/<name>.md` registered in `plugin.json` and valid frontmatter |
| MCP server fails to start | Check launcher permissions (`chmod +x`), env vars, and probe directly with `mcp tools <cmd>` |
| Hooks not firing | Check `hooks/hooks.json` syntax, script executable bit, and exit code / stderr |

Load [troubleshooting.md](../plugin/references/troubleshooting.md) for deep diagnostics.

## Mode 4: `mcp-cli` (On-Demand MCP Inspection)

Load [references/mcp-cli.md](references/mcp-cli.md). Requires `mcp` CLI (`~/.local/bin/mcp`):
- `mcp tools <server-command>` / `mcp tools --format json <server-command>`
- `mcp resources <server-command>` / `mcp prompts <server-command>`
- `mcp call <tool_name> --params '<json>' <server-command>`

## Legacy Compatibility

Supersedes `interplug:plugin` (`create-plugin`), `interplug:validate`, `interplug:troubleshoot`, and `interdev:{mcp-cli,working-with-claude-code}`.
