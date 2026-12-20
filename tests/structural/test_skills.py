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
    (r"https?://localhost(?::\d+)?(?:/|\b)", "hardcoded localhost URL"),
    (
        r"\b(?:localhost|127\.0\.0\.1|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+|100\.(?:6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.\d+\.\d+)(?::\d+)?\b",
        "hardcoded local/private network address",
    ),
    (r"\b[a-z0-9-]+\.(?:internal|lan|corp|ts\.net)\b", "internal/private domain suffix"),
    (r"\b(?:ghp|gho|ghs|ghu|ghr|github_pat)_[A-Za-z0-9_]+\b", "leaked GitHub token"),
)

NEGATION_RE = re.compile(
    r"\b(?:never|do not|don't|must not|prohibit(?:ed)?|forbid(?:den)?|avoid|skip|omit|without)\b",
    re.IGNORECASE,
)
AFFIRMATIVE_OVERRIDE_RE = re.compile(
    r"\b(?:always|force|should|must)\s+(?:bypass|use|push|pass|ship|publish|delete)\b",
    re.IGNORECASE,
)


def _clause_before(plain: str, pos: int, window: int = 80) -> str:
    """Return the clause immediately preceding pos within the same sentence."""
    prefix = plain[max(0, pos - window) : pos]
    return re.split(r"[.;:\n—]", prefix)[-1]


def _assert_preceding_negation(plain: str, pos: int, *, label: str, target: str) -> None:
    """Assert that target at pos is negated in its local clause and not affirmatively permitted."""
    clause = _clause_before(plain, pos, window=80)
    assert NEGATION_RE.search(clause), (
        f"{label} mentions {target} without negation in clause: {clause!r}"
    )
    assert not AFFIRMATIVE_OVERRIDE_RE.search(clause), (
        f"{label} affirmatively permits {target} in clause: {clause!r}"
    )


def _assert_no_preceding_negation(plain: str, pos: int, *, label: str, target: str) -> None:
    """Assert that required imperative target at pos is not negated in its local clause."""
    clause = _clause_before(plain, pos, window=48)
    assert not NEGATION_RE.search(clause), (
        f"{label} negates required action {target} in clause: {clause!r}"
    )


def _assert_public_hygiene(text: str, *, label: str) -> None:
    """Ensure public repo docs contain no hardcoded machine paths, private/loopback addresses, internal domains, or tokens."""
    for pattern, desc in PUBLIC_HYGIENE_FORBIDDEN:
        match = re.search(pattern, text, re.IGNORECASE)
        assert match is None, f"{label} violates public hygiene ({desc}): {match.group(0)!r}"


def _assert_marketplace_guardrails(
    text: str, *, label: str, is_reference: bool = False
) -> None:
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
    for line in plain.splitlines():
        if "validate-marketplace.py" in line and "--check-sources" in line:
            assert "--require-visible" in line or line.rstrip().endswith("\\"), (
                f"{label} invokes validate-marketplace.py --check-sources without --require-visible: {line!r}"
            )
            assert "GITHUB_TOKEN" in line or "pass" in line.lower(), (
                f"{label} invokes validate-marketplace.py --check-sources without GITHUB_TOKEN: {line!r}"
            )

    # 2. UTF-8-preserving JSON edits for marketplace.json
    assert "marketplace.json" in plain, f"{label} must reference marketplace.json"
    assert "ensure_ascii=False" in text, f"{label} must require ensure_ascii=False"
    assert "ensure_ascii=True" not in text, f"{label} must not prescribe ensure_ascii=True"
    assert "indent=2" in text, f"{label} must require indent=2 JSON formatting"
    assert (
        "trailing newline" in plain.lower() or '+ "\\n"' in text
    ), f"{label} must require a trailing newline when serializing JSON"

    # 3. Protected-branch GH006 race recovery — wait/poll for checks, NEVER bypass with --admin
    assert "GH006" in plain, f"{label} must cover GH006 protected-branch race recovery"
    wait_matches = list(
        re.finditer(
            r"\bwait\b.{0,140}check-runs.{0,160}completed:success",
            plain,
            re.IGNORECASE | re.DOTALL,
        )
    )
    assert wait_matches, f"{label} must require waiting for check-runs to reach completed:success"
    for match in wait_matches:
        _assert_no_preceding_negation(plain, match.start(), label=label, target="wait for check-runs")
    for match in re.finditer(r"\bpoll\b.{0,50}check-runs", plain, re.IGNORECASE):
        _assert_no_preceding_negation(plain, match.start(), label=label, target="poll check-runs")
    for verb in ("push", "unlock", "resync"):
        assert re.search(rf"\b{verb}\b", plain, re.IGNORECASE), (
            f"{label} GH006 recovery must include '{verb}'"
        )
    admin_matches = list(re.finditer(r"--admin\b", plain))
    assert admin_matches, f"{label} must explicitly prohibit --admin bypass on GH006"
    for match in admin_matches:
        _assert_preceding_negation(plain, match.start(), label=label, target="--admin")
    if is_reference:
        assert "publish-candidate/" in plain, (
            f"{label} must document pushing exact SHA to publish-candidate/<id> when no checks exist"
        )
        rebase_matches = list(re.finditer(r"\brebase\b", plain, re.IGNORECASE))
        assert rebase_matches, f"{label} must warn not to rebase/amend candidate commits"
        for match in rebase_matches:
            _assert_preceding_negation(plain, match.start(), label=label, target="rebase")
        assert re.search(r"empty\s+check-run\s+list\s+is\s+not\s+a\s+pass", plain, re.IGNORECASE), (
            f"{label} must state that an empty check-run list is not a pass"
        )

    # 4. Staged rollout order (canonical host before dependent shims) & version agreement
    assert re.search(
        r"canonical\s+host\s+plugins?.{0,100}live\s+(?:installed\s+)?cache.{0,80}\bbefore\b.{0,60}(?:dependent\s+)?shim",
        plain,
        re.IGNORECASE | re.DOTALL,
    ), f"{label} must require canonical host plugins + live cache before dependent shims"
    for match in re.finditer(
        r"\b(?:ship|publish)\s+(?:dependent\s+)?shims?\s+(?:ahead|before)\b",
        plain,
        re.IGNORECASE,
    ):
        _assert_preceding_negation(plain, match.start(), label=label, target="ship shims ahead")
    assert re.search(
        r"binary(?:\s+and\s+|/)manifest\s+version\s+agreement",
        plain,
        re.IGNORECASE,
    ), f"{label} must require binary/manifest version agreement"

    # 5. Reversible backup (<60s rollback), --scoped, prior cache retention & MCP override SHA-256
    assert "--scoped" in text, f"{label} must require --scoped publishing during cutovers"
    assert "(or `scripts/bump-version.sh`)" not in text, (
        f"{label} must not list bare scripts/bump-version.sh as equivalent to --scoped"
    )
    snap_matches = list(
        re.finditer(
            r"\b(?:snapshot|back\s*up)\s+[^\n]{0,40}installed_plugins\.json[^\n]{0,220}\bbefore\b[^\n]{0,40}(?:running\s+)?(?:cache|plugin)\s+updates?",
            plain,
            re.IGNORECASE,
        )
    )
    assert snap_matches, (
        f"{label} must require snapshotting installed_plugins.json and MCP overrides BEFORE cache updates"
    )
    for match in snap_matches:
        _assert_no_preceding_negation(plain, match.start(), label=label, target="snapshot/back up")
    for match in re.finditer(
        r"\b(?:snapshot|back\s*up)\b[^\n]{0,60}(?:cache\s+updates|installed_plugins\.json)",
        plain,
        re.IGNORECASE,
    ):
        _assert_no_preceding_negation(plain, match.start(), label=label, target="snapshot/back up")
    assert not re.search(
        r"\b(?:snapshot|back\s*up)\b[^\n]{0,240}\bafter\b[^\n]{0,40}(?:running\s+)?(?:cache|plugin)\s+updates?",
        plain,
        re.IGNORECASE,
    ), f"{label} must not snapshot installed_plugins.json AFTER cache updates"
    assert "<60s" in plain, f"{label} must specify <60s rollback guarantee"
    keep_matches = list(
        re.finditer(r"\bkeep\s+prior\s+cache\s+dir", plain, re.IGNORECASE)
    )
    delete_matches = list(
        re.finditer(
            r"\bdelete\s+(?:previous|prior)\b[^.;\n]{0,40}cache",
            plain,
            re.IGNORECASE,
        )
    )
    assert keep_matches or delete_matches, (
        f"{label} must require keeping prior cache directories intact during cutover"
    )
    for match in keep_matches:
        _assert_no_preceding_negation(plain, match.start(), label=label, target="keep prior cache dirs")
    for match in delete_matches:
        _assert_preceding_negation(plain, match.start(), label=label, target="delete prior cache dirs")
    reapply_matches = list(
        re.finditer(
            r"\bre-apply\s+(?:and|&)\s+SHA-256\s+verify\s+overrides",
            plain,
            re.IGNORECASE,
        )
    )
    assert reapply_matches, f"{label} must require re-applying and SHA-256 verifying MCP overrides"
    for match in reapply_matches:
        _assert_no_preceding_negation(plain, match.start(), label=label, target="re-apply overrides")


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
        (ap / "SKILL.md", False),
        (ap / "SKILL-compact.md", False),
        (ap / "references" / "marketplace-release-guardrails.md", True),
    )
    for path, is_ref in targets:
        _assert_marketplace_guardrails(
            path.read_text(encoding="utf-8"), label=path.name, is_reference=is_ref
        )


@pytest.mark.parametrize(
    "doc_relpath,is_reference",
    [
        ("SKILL.md", False),
        ("SKILL-compact.md", False),
        ("references/marketplace-release-guardrails.md", True),
    ],
)
def test_marketplace_guardrails_planted_inversion_controls(
    skills_dir, doc_relpath, is_reference
):
    """Planted inversions (flipping never --admin, dropping ensure_ascii=False, negating wait/snapshot/cache/shim rules) MUST fail assertions."""
    base_text = (skills_dir / "aleph-plugin" / doc_relpath).read_text(encoding="utf-8")
    _assert_marketplace_guardrails(
        base_text, label=f"{doc_relpath} (baseline)", is_reference=is_reference
    )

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
        (
            "negate wait for check-runs",
            re.sub(
                r"\bwait\s+for\b",
                "do not wait for",
                base_text,
                count=1,
                flags=re.IGNORECASE,
            ),
        ),
        (
            "snapshot after cache updates",
            re.sub(
                r"\bbefore\b(\s+(?:running\s+)?(?:cache|plugin)\s+updates?)",
                r"after\1",
                base_text,
                flags=re.IGNORECASE,
            ),
        ),
        (
            "delete prior/previous cache directories",
            (
                re.sub(
                    r"\bDo not delete previous version cache directories\b",
                    "Delete previous version cache directories",
                    base_text,
                )
                if is_reference
                else re.sub(
                    r"\bkeep prior cache dirs\b",
                    "delete prior cache dirs",
                    base_text,
                    flags=re.IGNORECASE,
                )
            ),
        ),
        (
            "negate re-apply overrides",
            re.sub(
                r"\bre-apply\b",
                "do not re-apply",
                base_text,
                count=1,
                flags=re.IGNORECASE,
            ),
        ),
    ]

    if is_reference:
        inversions.extend(
            [
                (
                    "negate poll check-runs",
                    re.sub(
                        r"\bPoll the target commit's check-runs\b",
                        "Do not poll the target commit's check-runs",
                        base_text,
                    ),
                ),
                (
                    "always ship shims ahead of host",
                    re.sub(
                        r"\bNever ship shims ahead\b",
                        "Always ship shims ahead",
                        base_text,
                    ),
                ),
                (
                    "allow rebasing candidate commit",
                    re.sub(
                        r"\bDo not rebase\b",
                        "Always rebase",
                        base_text,
                    ),
                ),
            ]
        )

    for mutation_name, mutated in inversions:
        assert mutated != base_text, (
            f"Planted inversion {mutation_name!r} was a no-op on {doc_relpath}"
        )
        with pytest.raises(AssertionError, match=".*"):
            _assert_marketplace_guardrails(
                mutated,
                label=f"{doc_relpath} ({mutation_name})",
                is_reference=is_reference,
            )
