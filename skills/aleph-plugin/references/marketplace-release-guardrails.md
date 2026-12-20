# Marketplace & Multi-Repo Plugin Release Guardrails

Operational guardrails for publishing multi-repo plugins and updating live plugin marketplaces without rate-limit false negatives, noisy JSON diffs, branch-protection races, broken shim ordering, or clobbered local MCP overrides.

## 1. Authenticated Source Verification

Run `gh auth status` first so `gh auth token` never silently expands to an empty string, then pass `GITHUB_TOKEN` when validating marketplace source visibility and commit reachability:

```bash
gh auth status
GITHUB_TOKEN="$(gh auth token)" python3 scripts/validate-marketplace.py \
  --check-sources --require-visible
```

- **Why:** Unauthenticated GitHub API requests share a low per-IP rate limit (60 req/hr). Validating a multi-plugin marketplace without `GITHUB_TOKEN` exhausts the quota mid-run and reports false unresolved or invisible source errors.
- **Gate:** Require exit code `0` with zero unresolved or hidden sources before pushing marketplace updates or refreshing local caches.

## 2. UTF-8-Preserving JSON Edits (`marketplace.json`)

Whenever editing `.claude-plugin/marketplace.json` (or `.claude-plugin/plugin.json`) programmatically from the marketplace root, serialize with `ensure_ascii=False`, two-space indentation, and a trailing newline:

```python
import json
from pathlib import Path

path = Path(".claude-plugin/marketplace.json")
data = json.loads(path.read_text(encoding="utf-8"))
# ... apply targeted version/entry updates ...
path.write_text(
    json.dumps(data, indent=2, ensure_ascii=False) + "\n",
    encoding="utf-8",
)
```

- **Why:** Python's default ASCII escaping turns Unicode arrows (`→`) and em-dashes (`—`) into `\u2192` / `\u2014`, generating noisy multi-line diffs across untouched plugin descriptions and hiding real version changes in code review.
- **Gate:** Check `git diff --stat` and `git diff` before committing; only the intended plugin entries should change.

## 3. Protected-Branch `GH006` Race Recovery

If pushing to a protected marketplace branch fails with `GH006` because a required status check (for example, `structural`) has not passed on the target commit:

1. **Push a candidate ref first when no checks exist:** A fresh commit pushed straight to protected `main` triggers no checks, so polling its SHA returns HTTP `422` (`No commit found for SHA`). Push that exact SHA to a `publish-candidate/<id>` ref (or PR branch — `ic publish` creates `publish-candidate/<id>` automatically) first. Do not rebase or amend between the passing check and the push to `main`; a rewritten SHA has no checks.
2. **Wait for green checks:** Poll the target commit's check-runs (`gh api repos/<owner>/<repo>/commits/<sha>/check-runs --jq '.check_runs[] | "\(.name): \(.status):\(.conclusion)"'`) until every required check is listed and reaches `completed:success` — an empty check-run list is **not** a pass.
3. **Advance `main`, unlock, and resync:** Once required checks are `completed:success`, push that exact SHA to `main`, release any publish lock (`ic publish unlock`), and resync the local marketplace clone.
4. **Never bypass with `--admin`:** Never use `--admin`, force-push, or weaken branch protection to work around `GH006`. If a required check fails, fix the failure on a new commit, push it to a candidate ref, and wait for `completed:success`.

## 4. Version-Agreement & Staged Rollout Order

Multi-plugin cutovers that split canonical hosts from thin compatibility shims must enforce two invariants:

- **Host-before-shim order:** Publish canonical host plugins and verify their live installed caches contain the new release **before** publishing dependent shim plugins that redirect to them. Never ship shims ahead of the canonical host plugin they target.
- **Binary and manifest version agreement:** Before tagging or bumping the marketplace, verify that every version declaration agrees with `.claude-plugin/plugin.json` — including compiled binary version variables (for example, Go `var version` / `-ldflags`), CLI `--version` output, language package manifests (`package.json`, `pyproject.toml`), and multi-host manifests (`kimi.plugin.json`). Pass `--strict-versions` to `validate-marketplace.py` to fail on version drift instead of warning.

## 5. Reversible Backup & Local HTTP MCP Proxy Preservation

Updating plugin caches overwrites cached `.claude-plugin/plugin.json` and `.mcp.json` files with upstream release contents. Protect local overrides and guarantee `<60s` rollback:

1. **Snapshot before cache updates:** Back up `~/.claude/plugins/installed_plugins.json` and every local HTTP MCP proxy override (any cached manifest or MCP config carrying local HTTP MCP proxy rewrites) into a timestamped backup directory before running plugin updates.
2. **Use `--scoped` and keep prior cache directories intact:** Always run `ic publish <version> --scoped` during cutovers (never unscoped `ic publish`, bare `scripts/bump-version.sh`, or `ic publish clean`, which prune prior cached versions across marketplaces). Do not delete previous version cache directories during cutover; retaining them keeps rollback under `<60s` (restore `installed_plugins.json` plus any saved override files and restart the host).
3. **Re-apply and SHA-256 verify overrides:** After cache updates complete, re-apply the local HTTP MCP proxy rewrites to the newly cached plugin manifests and verify each rewritten file with `sha256sum` against the expected post-rewrite digest before closing the release.
