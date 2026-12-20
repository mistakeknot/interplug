"""Tests for skill structure."""

import re
from pathlib import Path

import pytest

from helpers import parse_frontmatter


SKILLS_DIR = Path(__file__).resolve().parent.parent.parent / "skills"
SKILL_DIRS = sorted(
    d for d in SKILLS_DIR.iterdir()
    if d.is_dir() and (d / "SKILL.md").exists()
) if SKILLS_DIR.is_dir() else []

PUBLIC_HYGIENE_FORBIDDEN = (
    (r"/(?:home|Users|root)/", "hardcoded machine home/root path"),
    (
        r"\b(?:localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+):\d+\b",
        "hardcoded local/private endpoint with port",
    ),
    (r"\b[a-z0-9-]+\.(?:internal|lan|corp|ts\.net)\b", "internal/private hostname"),
    (r"\b(?:ghp|gho|ghs|ghu|github_pat)_[A-Za-z0-9_]+\b", "leaked GitHub token"),
)


def _assert_public_hygiene(text: str, *, label: str) -> None:
    """Ensure public repo docs contain no private paths, hosts, proxies, or tracker IDs."""
    for pattern, desc in PUBLIC_HYGIENE_FORBIDDEN:
        match = re.search(pattern, text, re.IGNORECASE)
        assert match is None, f"{label} violates public hygiene ({desc}): {match.group(0)!r}"


def _assert_marketplace_guardrails(text: str, *, label: str) -> None:
    """Meaning-preserving assertions for marketplace & multi-repo plugin release guardrails."""
    plain = re.sub(r"[*`]+", "", text)

    # 1. Authenticated source verification (GITHUB_TOKEN + validate-marketplace.py)
    assert re.search(
        r'GITHUB_TOKEN\s*=\s*"?\$\(gh auth token\)"?', plain
    ), f"{label} must require GITHUB_TOKEN=\"$(gh auth token)\" for source checks"
    assert re.search(
        r"validate-marketplace\.py[\s\\]+--check-sources[\s\\]+--require-visible",
        plain,
    ), f"{label} must document validate-marketplace.py --check-sources --require-visible"

    # 2. UTF-8-preserving JSON edits for marketplace.json
    assert "marketplace.json" in plain, f"{label} must reference marketplace.json"
    assert "ensure_ascii=False" in text, f"{label} must require ensure_ascii=False"
    assert "ensure_ascii=True" not in text, f"{label} must not prescribe ensure_ascii=True"
    assert "indent=2" in text, f"{label} must require indent=2 JSON formatting"
    assert (
        "trailing newline" in plain.lower() or '+ "\\n"' in text
    ), f"{label} must require a trailing newline when serializing JSON"

    # 3. Protected-branch GH006 race recovery — wait for checks, NEVER bypass with --admin
    assert "GH006" in plain, f"{label} must cover GH006 protected-branch race recovery"
    assert re.search(
        r"wait\b.{0,120}check-runs.{0,120}completed:success",
        plain,
        re.IGNORECASE | re.DOTALL,
    ), f"{label} must require waiting for check-runs to reach completed:success"
    for verb in ("push", "unlock", "resync"):
        assert re.search(rf"\b{verb}\b", plain, re.IGNORECASE), (
            f"{label} GH006 recovery must include '{verb}'"
        )
    admin_matches = list(re.finditer(r"--admin\b", plain))
    assert admin_matches, f"{label} must explicitly prohibit --admin bypass on GH006"
    for match in admin_matches:
        prefix = plain[max(0, match.start() - 80) : match.start()]
        clause = re.split(r"[.;:\n—]", prefix)[-1]
        assert re.search(
            r"\b(?:never|do not|don't|must not|prohibit(?:ed)?|forbid(?:den)?)\b",
            clause,
            re.IGNORECASE,
        ), f"{label} mentions --admin without negation in clause: {clause!r}"
        assert not re.search(
            r"\b(?:always|force|should|must)\s+(?:bypass|use|push|pass)\b",
            clause,
            re.IGNORECASE,
        ), f"{label} affirmatively permits --admin in clause: {clause!r}"

    # 4. Staged rollout order (canonical host before dependent shims) & version agreement
    assert re.search(
        r"canonical\s+host\s+plugins?.{0,100}live\s+(?:installed\s+)?cache.{0,80}\bbefore\b.{0,60}(?:dependent\s+)?shim",
        plain,
        re.IGNORECASE | re.DOTALL,
    ), f"{label} must require canonical host plugins + live cache before dependent shims"
    assert not re.search(
        r"publish\s+(?:dependent\s+)?shims?\s+before\s+(?:canonical\s+)?host",
        plain,
        re.IGNORECASE,
    ), f"{label} must not invert host-before-shim rollout order"
    assert re.search(
        r"binary(?:\s+and\s+|/)manifest\s+version\s+agreement",
        plain,
        re.IGNORECASE,
    ), f"{label} must require binary/manifest version agreement"

    # 5. Reversible backup (<60s rollback) & local HTTP MCP proxy override SHA-256 verification
    assert re.search(
        r"(?:snapshot|back\s*up)\s+.{0,40}installed_plugins\.json.{0,80}local\s+HTTP\s+MCP\s+proxy\s+overrides?",
        plain,
        re.IGNORECASE | re.DOTALL,
    ), f"{label} must require snapshotting installed_plugins.json and local HTTP MCP proxy overrides"
    assert "<60s" in plain, f"{label} must specify <60s rollback guarantee"
    assert re.search(
        r"(?:keep\s+prior\s+cache\s+dir|do\s+not\s+delete\s+previous\s+version\s+cache\s+dir)",
        plain,
        re.IGNORECASE,
    ), f"{label} must forbid deleting prior cache directories during cutover"
    assert re.search(
        r"re-apply\s+(?:and|&)\s+SHA-256\s+verify\s+overrides",
        plain,
        re.IGNORECASE,
    ), f"{label} must require re-applying and SHA-256 verifying MCP overrides"


def test_skill_count(skills_dir):
    """Total skill count matches expected value."""
    if not skills_dir.is_dir():
        assert 3 == 0
        return
    dirs = sorted(
        d for d in skills_dir.iterdir()
        if d.is_dir() and (d / "SKILL.md").exists()
    )
    assert len(dirs) == 4, (
        f"Expected 4 skills (aleph-plugin + 3 shims), found {len(dirs)}: {[d.name for d in dirs]}"
    )


@pytest.mark.parametrize("skill_dir", SKILL_DIRS, ids=lambda p: p.name)
def test_skill_has_frontmatter(skill_dir):
    """Each SKILL.md has valid YAML frontmatter with 'name' and 'description'."""
    fm, _ = parse_frontmatter(skill_dir / "SKILL.md")
    assert fm is not None, f"{skill_dir.name}/SKILL.md has no frontmatter"
    assert "description" in fm, f"{skill_dir.name}/SKILL.md frontmatter missing 'description'"


def test_aleph_plugin_and_shims_contract(skills_dir):
    """aleph-plugin stays under budget, resolves all relative links, passes hygiene, and shims redirect cleanly."""
    ap = skills_dir / "aleph-plugin"
    full = ap / "SKILL.md"
    compact = ap / "SKILL-compact.md"
    mcp_ref = ap / "references" / "mcp-cli.md"
    guardrails_ref = ap / "references" / "marketplace-release-guardrails.md"

    assert full.is_file() and compact.is_file() and mcp_ref.is_file() and guardrails_ref.is_file()
    assert len(full.read_bytes()) <= 6144
    assert len(compact.read_bytes()) <= 2048

    for p in (full, compact, guardrails_ref):
        txt = p.read_text(encoding="utf-8")
        _assert_public_hygiene(txt, label=p.name)
        for target in re.findall(r"\[[^\]]+\]\(([^)#]+)\)", txt):
            if target.startswith(("http://", "https://", "mailto:")):
                continue
            assert (p.parent / target).resolve().is_file(), f"Broken link in {p.name}: {target}"

    for p in (full, compact):
        txt = p.read_text(encoding="utf-8")
        assert "(references/marketplace-release-guardrails.md)" in txt, (
            f"{p.name} must link to references/marketplace-release-guardrails.md"
        )

    # Wave S3 wording fix: accurate command-vs-skill collision phrasing
    full_txt = full.read_text(encoding="utf-8")
    assert "commands shadow skills" not in full_txt.lower()
    assert "ambiguous host routing" in full_txt.lower()

    for shim in ("plugin", "validate", "troubleshoot"):
        stext = (skills_dir / shim / "SKILL.md").read_text(encoding="utf-8")
        assert len(stext.encode("utf-8")) <= 2048
        assert "interplug:aleph-plugin" in stext
        assert "deprecated" in stext.lower()


def test_aleph_plugin_marketplace_guardrails(skills_dir):
    """SKILL.md, SKILL-compact.md, and marketplace-release-guardrails.md enforce all cutover guardrails."""
    ap = skills_dir / "aleph-plugin"
    targets = (
        ap / "SKILL.md",
        ap / "SKILL-compact.md",
        ap / "references" / "marketplace-release-guardrails.md",
    )
    for path in targets:
        _assert_marketplace_guardrails(path.read_text(encoding="utf-8"), label=path.name)


@pytest.mark.parametrize(
    "doc_relpath",
    [
        "SKILL.md",
        "SKILL-compact.md",
        "references/marketplace-release-guardrails.md",
    ],
)
def test_marketplace_guardrails_planted_inversion_controls(skills_dir, doc_relpath):
    """Planted inversions (flipping never --admin, dropping ensure_ascii=False, etc.) MUST fail assertions."""
    base_text = (skills_dir / "aleph-plugin" / doc_relpath).read_text(encoding="utf-8")
    _assert_marketplace_guardrails(base_text, label=f"{doc_relpath} (baseline)")

    inversions = [
        (
            "flip never --admin to always",
            re.sub(r"\bnever\b", "always", base_text, flags=re.IGNORECASE),
        ),
        (
            "strip negation before --admin",
            re.sub(
                r"\b(?:never|do not|don't|must not)\b(\*{0,2}\s+(?:(?:bypass|use)\s+)?(?:with\s+)?`?--admin`?)",
                r"use\1",
                base_text,
                flags=re.IGNORECASE,
            ),
        ),
        (
            "remove ensure_ascii=False",
            base_text.replace("ensure_ascii=False", "ensure_ascii=True"),
        ),
        (
            "drop ensure_ascii=False entirely",
            base_text.replace("ensure_ascii=False", "standard_json"),
        ),
        (
            "remove GITHUB_TOKEN",
            base_text.replace("GITHUB_TOKEN", "UNAUTH_TOKEN"),
        ),
        (
            "invert host-before-shim order",
            re.sub(
                r"\bbefore\b(\*{0,2}\s+(?:publishing\s+)?dependent\s+shim)",
                r"after\1",
                base_text,
                flags=re.IGNORECASE,
            ),
        ),
        (
            "remove SHA-256 verification",
            re.sub(r"SHA-256", "manual", base_text, flags=re.IGNORECASE),
        ),
    ]

    for mutation_name, mutated in inversions:
        assert mutated != base_text, (
            f"Planted inversion {mutation_name!r} was a no-op on {doc_relpath}"
        )
        with pytest.raises(AssertionError, match=".*"):
            _assert_marketplace_guardrails(
                mutated, label=f"{doc_relpath} ({mutation_name})"
            )
