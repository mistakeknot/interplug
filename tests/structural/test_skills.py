"""Tests for skill structure, guardrails, links, and canonical coexistence."""

import copy
import hashlib
import json
import re
import shutil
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

_FENCED_CODE_RE = re.compile(r"```.*?```|~~~.*?~~~", flags=re.DOTALL)
_INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*$", flags=re.MULTILINE)
_MD_LINK_RE = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")

ALEPH_SKILL_EXPECTED_REFERENCES = (
    "audit-checklist.md",
    "be-clear-and-direct.md",
    "executable-code.md",
    "official-spec.md",
    "persuasion-principles.md",
    "recommended-structure.md",
    "skill-structure.md",
    "testing-skills-with-subagents.md",
)


def _strip_fenced_code(text: str) -> str:
    return _FENCED_CODE_RE.sub("", text)


def _strip_code(text: str) -> str:
    return _INLINE_CODE_RE.sub(
        lambda m: "" if "](" in m.group(0) else "code",
        _strip_fenced_code(text),
    )


def _github_heading_slugs(text: str) -> set[str]:
    """Return GitHub-style markdown heading anchor slugs for a document."""
    used: set[str] = set()
    for _, raw_heading in _HEADING_RE.findall(_strip_fenced_code(text)):
        heading = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", raw_heading)
        heading = heading.replace("`", "").replace("*", "").strip().lower()
        base = re.sub(r"[^\w\s-]", "", heading).replace(" ", "-")
        slug = base
        suffix = 1
        while slug in used:
            slug = f"{base}-{suffix}"
            suffix += 1
        used.add(slug)
    return used


def _extract_relative_markdown_links(text: str) -> list[str]:
    """Extract relative markdown link targets, preserving any #anchor fragment."""
    links: list[str] = []
    for target in _MD_LINK_RE.findall(_strip_code(text)):
        if target.startswith(("http://", "https://", "mailto:")):
            continue
        links.append(target)
    return links


def _assert_markdown_links_resolve(
    source_path: Path, text: str | None = None
) -> list[str]:
    """Assert every relative markdown link and #anchor in source_path resolves."""
    content = source_path.read_text(encoding="utf-8") if text is None else text
    targets = _extract_relative_markdown_links(content)
    for raw_target in targets:
        file_part, has_anchor, anchor = raw_target.partition("#")
        target_path = (
            source_path
            if file_part == ""
            else (source_path.parent / file_part).resolve()
        )
        assert target_path.is_file(), (
            f"Broken link in {source_path.name}: {raw_target}"
        )
        if has_anchor:
            assert anchor, f"Empty anchor in {source_path.name}: {raw_target}"
            target_text = (
                content
                if target_path == source_path and text is not None
                else target_path.read_text(encoding="utf-8")
            )
            slugs = _github_heading_slugs(target_text)
            assert anchor in slugs, (
                f"Broken anchor in {source_path.name}: {raw_target} "
                f"(expected one of {sorted(slugs)} in {target_path.name})"
            )
    return targets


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
    scoped_cmd_matches = list(
        re.finditer(r"\bic\s+publish\s+<[^>]+>\s+--scoped\b", plain)
    )
    assert scoped_cmd_matches, (
        f"{label} must require 'ic publish <version> --scoped' during cutovers"
    )
    for match in scoped_cmd_matches:
        _assert_no_preceding_negation(
            plain, match.start(), label=label, target="ic publish --scoped"
        )
        assert not re.search(
            r"\bunscoped\b",
            _clause_before(plain, match.start(), window=48),
            re.IGNORECASE,
        ), f"{label} qualifies scoped ic publish as unscoped"
    bare_ic_publish = re.search(
        r"\bic\s+publish\s+<[^>]+>(?!\s+--scoped\b)", plain
    )
    assert bare_ic_publish is None, (
        f"{label} invokes versioned 'ic publish' without --scoped: {bare_ic_publish.group(0)!r}"
    )
    scoped_matches = list(re.finditer(r"--scoped\b", plain))
    assert scoped_matches, f"{label} must require --scoped publishing during cutovers"
    for match in scoped_matches:
        _assert_no_preceding_negation(plain, match.start(), label=label, target="--scoped")
        assert not re.search(
            r"\boptional(?:ly)?\b",
            _clause_before(plain, match.start(), window=48),
            re.IGNORECASE,
        ), f"{label} marks --scoped optional"
    assert re.search(
        r"\bnever\s+unscoped\s+ic\s+publish\b", plain, re.IGNORECASE
    ), f"{label} must explicitly prohibit unscoped 'ic publish' with 'never'"
    for match in re.finditer(r"\bunscoped\s+ic\s+publish\b", plain, re.IGNORECASE):
        _assert_preceding_negation(
            plain, match.start(), label=label, target="unscoped ic publish"
        )
    assert re.search(
        r"\bnever\s+unscoped\s+ic\s+publish\b[^()\n;]{0,80}\bbare\s+scripts/bump-version\.sh\b",
        plain,
        re.IGNORECASE,
    ), f"{label} must explicitly prohibit bare scripts/bump-version.sh under the 'never' cutover rule"
    if is_reference:
        assert re.search(
            r"\bnever\s+unscoped\s+ic\s+publish\b[^()\n;]{0,120}\bic\s+publish\s+clean\b",
            plain,
            re.IGNORECASE,
        ), f"{label} must explicitly prohibit 'ic publish clean' under the 'never' cutover rule"
    for match in re.finditer(
        r"\bprune\w*\s+prior\s+(?:cached?\s+(?:versions?|dirs?|directories)|caches?)\b",
        plain,
        re.IGNORECASE,
    ):
        clause = _clause_before(plain, match.start(), window=48)
        assert re.search(r"\bwhich\b", clause, re.IGNORECASE) or NEGATION_RE.search(clause), (
            f"{label} prescribes pruning prior caches in clause: {clause!r}"
        )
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


def _extract_planted_inversion_rule_block(text: str, *, label: str) -> str:
    """Isolate the Planted-Inversion Test Rule section or item from a skill doc."""
    section = re.search(
        r"^##[ \t]+Planted-Inversion Test Rule\b.*?(?=^##[ \t]+|\Z)",
        text,
        flags=re.MULTILINE | re.DOTALL,
    )
    if section:
        return section.group(0)
    bullet = re.search(
        r"^-[ \t]+(?:\[\s*\][ \t]+)?[^\n]*Planted-Inversion Test Rule[^\n]*",
        text,
        flags=re.MULTILINE,
    )
    if bullet:
        return bullet.group(0)
    raise AssertionError(f"{label}: missing Planted-Inversion Test Rule block")


def _assert_planted_inversion_rule(
    text: str, *, label: str, doc_kind: str
) -> None:
    """Assert meaning-preserving clauses and polarity of the Planted-Inversion Test Rule."""
    block = _extract_planted_inversion_rule_block(text, label=label)
    clause = re.sub(r"\s+", " ", block.replace("**", "")).strip()

    assert not re.search(
        r"\b(?:never|not|without|cannot|no\s+longer|optionally|need\s+not|do\s+not|don't)\s+"
        r"(?:include\s+at\s+least\s+one|require\s+at\s+least\s+one|"
        r"proving\s+that|prove\s+that|causes?\s+the\s+test|"
        r"assert\s+the|enforce\s+the|verify\s+guardrail)\b",
        clause,
        flags=re.IGNORECASE,
    ), f"{label}: negation detected before a mandatory rule clause"

    assert not re.search(
        r"\b(?:this\s+)?control\s+is\s+optional\b|\boptional\s+control\b",
        clause,
        flags=re.IGNORECASE,
    ), f"{label}: planted-inversion control must not be marked optional"

    assert re.search(
        r"safety,\s+authority,\s+or\s+fail-closed\s+guardrails?"
        r"(?:\s+in\s+a\s+`SKILL\.md`\s+or\s+reference)?\s+MUST\b",
        clause,
    ), f"{label}: rule must bind safety, authority, or fail-closed guardrails directly to MUST"

    assert re.search(
        r"\bMUST\s+assert\s+the\s+meaning-preserving\s+clause"
        r"\s+\(whole\s+rule,\s+polarity,\s+or\s+forbidden\s+inverse\),\s+"
        r"NEVER\s+isolated\s+keyword\s+presence\b",
        clause,
    ), (
        f"{label}: rule must require asserting the meaning-preserving clause "
        "(whole rule, polarity, or forbidden inverse) and explicitly forbid isolated keyword presence"
    )

    assert not re.search(
        r"\b(?:MAY|CAN|OPTIONAL(?:LY)?|ALLOW(?:S|ED)?|OR)\s+"
        r"(?:use\s+)?isolated\s+keyword\s+presence\b",
        clause,
        flags=re.IGNORECASE,
    ), f"{label}: rule must never permit isolated keyword presence"

    assert re.search(
        r"\b(?:include|require)\s+at\s+least\s+one\s+planted-inversion\s+control\b",
        clause,
        flags=re.IGNORECASE,
    ), f"{label}: rule must require at least one planted-inversion control"

    assert re.search(
        r"proving\s+that\s+inverting\s+or\s+weakening\s+the\s+guardrail\b"
        r".{0,220}?\bcauses\s+the\s+test\s+to\s+FAIL\b",
        clause,
    ), (
        f"{label}: planted-inversion control must prove that inverting or "
        "weakening the guardrail causes the test to FAIL"
    )

    assert not re.search(
        r"inverting\s+or\s+weakening\s+the\s+guardrail\b"
        r".{0,220}?\bcauses\s+the\s+test\s+to\s+PASS\b",
        clause,
        flags=re.IGNORECASE,
    ), f"{label}: inverted polarity detected (guardrail inversion must FAIL, not PASS)"

    if doc_kind in ("full", "checklist"):
        assert re.search(
            r"\bevery\s+structural\s+or\s+eval\s+test\s+protecting\s+a\s+"
            r"safety,\s+authority,\s+or\s+fail-closed\s+guardrail\b",
            clause,
            flags=re.IGNORECASE,
        ), f"{label}: rule must apply to every structural or eval test protecting a guardrail"

    if doc_kind == "full":
        assert "MUST enforce the rule's meaning, not token presence" in clause, (
            f"{label}: rule must require enforcing the rule's meaning, not token presence"
        )
        assert "verify guardrail tests against this rule" in clause, (
            f"{label}: audit mode must verify guardrail tests against this rule"
        )

    if doc_kind == "checklist":
        assert (
            "FAIL if only keyword checks exist, or SKIP if the skill has no "
            "safety, authority, or fail-closed guardrails"
        ) in clause, (
            f"{label}: checklist item must require FAIL for keyword-only checks "
            "and restrict SKIP to skills without safety/authority/fail-closed guardrails"
        )

    if doc_kind in ("full", "compact"):
        assert re.search(
            r"in-memory\s+mutated\s+string", clause, flags=re.IGNORECASE
        ), f"{label}: rule must document the in-memory mutated string helper pattern"
        assert re.search(
            r"`INCOMPLETE`/`PASS`.*dropping\s+a\s+mandatory\s+case"
            r".*turning\s+a\s+prohibition\s+into\s+permission",
            clause,
        ), f"{label}: rule must include concrete inversion examples"


def _assert_audit_checklist_rubric_counts(text: str) -> None:
    """Assert Output Format rubric denominators match checkbox counts per section."""
    section_counts: dict[str, int] = {}
    current_section: str | None = None
    in_checklist = False
    for line in text.splitlines():
        if line.startswith("## "):
            in_checklist = line.strip() == "## Audit Checklist"
            current_section = None
            continue
        if not in_checklist:
            continue
        if line.startswith("### "):
            current_section = line[4:].strip()
            section_counts[current_section] = 0
        elif current_section is not None and line.startswith("- [ ] "):
            section_counts[current_section] += 1

    output_match = re.search(
        r"^##[ \t]+Output Format\b.*", text, flags=re.MULTILINE | re.DOTALL
    )
    assert output_match, "audit-checklist.md missing '## Output Format' section"
    rubric_matches = re.findall(
        r"^([A-Za-z][A-Za-z -]+):[ \t]+\{N\}/(\d+)[ \t]+pass$",
        output_match.group(0),
        flags=re.MULTILINE,
    )
    assert len(rubric_matches) >= 5, (
        f"Expected at least 5 rubric lines in Output Format, found {rubric_matches}"
    )
    for section_name, expected_str in rubric_matches:
        assert section_name in section_counts, (
            f"Rubric references unknown checklist section: {section_name}"
        )
        expected = int(expected_str)
        actual = section_counts[section_name]
        assert actual == expected, (
            f"Rubric count mismatch for {section_name}: "
            f"Output Format says {{N}}/{expected} pass but checklist has {actual} items"
        )


def _compute_compact_manifest(skill_dir: Path) -> dict[str, str]:
    """Compute canonical gen-skill-compact.sh manifest {basename: sha256} for a skill dir."""
    files: list[Path] = []
    skill_md = skill_dir / "SKILL.md"
    if skill_md.is_file():
        files.append(skill_md)
    for sub in ("phases", "references"):
        subdir = skill_dir / sub
        if subdir.is_dir():
            files.extend(sorted(subdir.glob("*.md")))
    return {
        f.name: hashlib.sha256(f.read_bytes()).hexdigest()
        for f in files
    }


def _assert_compact_manifest_synced(skill_dir: Path, *, label: str) -> None:
    """Assert SKILL.md, SKILL-compact.md, and .skill-compact-manifest.json are present, budgeted, and in sync."""
    full = skill_dir / "SKILL.md"
    compact = skill_dir / "SKILL-compact.md"
    manifest_path = skill_dir / ".skill-compact-manifest.json"

    assert full.is_file(), f"{label}: missing SKILL.md"
    assert compact.is_file(), f"{label}: missing SKILL-compact.md"
    assert manifest_path.is_file(), f"{label}: missing .skill-compact-manifest.json"

    full_bytes = full.read_bytes()
    compact_bytes = compact.read_bytes()
    assert 0 < len(full_bytes) <= 6144, (
        f"{label}: SKILL.md size {len(full_bytes)} B exceeds 6144 B budget"
    )
    assert 0 < len(compact_bytes) <= 2048, (
        f"{label}: SKILL-compact.md size {len(compact_bytes)} B exceeds 2048 B budget"
    )

    try:
        recorded = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise AssertionError(
            f"{label}: invalid JSON in .skill-compact-manifest.json: {exc}"
        ) from exc

    assert isinstance(recorded, dict) and "SKILL.md" in recorded, (
        f"{label}: .skill-compact-manifest.json must be a JSON object containing 'SKILL.md'"
    )
    expected = _compute_compact_manifest(skill_dir)
    assert recorded == expected, (
        f"{label}: .skill-compact-manifest.json out of sync with disk files "
        f"(recorded keys={sorted(recorded)}, expected keys={sorted(expected)})"
    )


def _assert_canonical_skills_coexistence(
    project_root: Path, plugin_json: dict
) -> None:
    """Assert aleph-plugin and aleph-skill coexist cleanly in interplug with zero collisions and synced manifests."""
    skills_dir = project_root / "skills"
    commands_dir = project_root / "commands"
    assert skills_dir.is_dir(), "Missing skills/ directory"

    raw_registered = plugin_json.get("skills", [])
    assert isinstance(raw_registered, list) and raw_registered, (
        "plugin.json must declare a non-empty 'skills' list"
    )

    normalized_registered: list[Path] = []
    seen_paths: set[Path] = set()
    for entry in raw_registered:
        resolved = (project_root / entry).resolve()
        assert resolved not in seen_paths, (
            f"Duplicate skill entry in plugin.json: {entry}"
        )
        seen_paths.add(resolved)
        assert resolved.is_dir() and (resolved / "SKILL.md").is_file(), (
            f"Registered skill missing on disk: {entry}"
        )
        normalized_registered.append(resolved)

    required_canonical = ("aleph-plugin", "aleph-skill")
    for canonical in required_canonical:
        canonical_path = (skills_dir / canonical).resolve()
        assert canonical_path in seen_paths, (
            f"Canonical skill './skills/{canonical}' must be registered in plugin.json"
        )

    disk_skill_dirs = sorted(
        d.resolve()
        for d in skills_dir.iterdir()
        if d.is_dir() and (d / "SKILL.md").is_file()
    )
    assert set(disk_skill_dirs) == seen_paths, (
        f"Mismatch between plugin.json skills and disk skills/ dirs: "
        f"unregistered={sorted(p.name for p in set(disk_skill_dirs) - seen_paths)}, "
        f"missing={sorted(p.name for p in seen_paths - set(disk_skill_dirs))}"
    )

    # Frontmatter name uniqueness + canonical dir-name agreement
    seen_names: dict[str, str] = {}
    for skill_path in disk_skill_dirs:
        fm, _ = parse_frontmatter(skill_path / "SKILL.md")
        assert fm is not None and "name" in fm, (
            f"{skill_path.name}/SKILL.md missing frontmatter 'name'"
        )
        name = str(fm["name"]).strip()
        assert name, f"{skill_path.name}/SKILL.md has empty frontmatter 'name'"
        assert name not in seen_names, (
            f"Frontmatter skill name collision: {name!r} used by both "
            f"{seen_names[name]!r} and {skill_path.name!r}"
        )
        seen_names[name] = skill_path.name
        if skill_path.name in required_canonical:
            assert name == skill_path.name, (
                f"Canonical skill dir {skill_path.name!r} must match frontmatter name {name!r}"
            )

    # Zero skill-dir vs command-stem collisions
    if commands_dir.is_dir():
        command_stems = {p.stem for p in commands_dir.glob("*.md")}
        skill_dir_names = {p.name for p in disk_skill_dirs}
        collisions = skill_dir_names & command_stems
        assert not collisions, (
            f"Skill directory vs command stem collision(s): {sorted(collisions)}"
        )

    # Sibling routing and self-containment checks
    ap_dir = skills_dir / "aleph-plugin"
    ask_dir = skills_dir / "aleph-skill"
    for fname in ("SKILL.md", "SKILL-compact.md"):
        ap_txt = (ap_dir / fname).read_text(encoding="utf-8")
        assert "interplug:aleph-skill" in ap_txt, (
            f"aleph-plugin/{fname} must route skill authoring to interplug:aleph-skill"
        )
        assert "interskill:aleph-skill" not in ap_txt, (
            f"aleph-plugin/{fname} must not route skill authoring to stale interskill:aleph-skill"
        )

        ask_txt = (ask_dir / fname).read_text(encoding="utf-8")
        assert "interplug:aleph-plugin" in ask_txt, (
            f"aleph-skill/{fname} must reference sibling interplug:aleph-plugin boundary"
        )
        assert "../skill/" not in ask_txt, (
            f"aleph-skill/{fname} must be self-contained without legacy '../skill/' paths"
        )

    # Synced compact manifests for both canonical skills
    for canonical in required_canonical:
        _assert_compact_manifest_synced(
            skills_dir / canonical, label=f"skills/{canonical}"
        )


def test_skill_count(skills_dir):
    """Total skill count matches expected value."""
    if not skills_dir.is_dir():
        assert 5 == 0
        return
    dirs = sorted(
        d for d in skills_dir.iterdir()
        if d.is_dir() and (d / "SKILL.md").exists()
    )
    assert len(dirs) == 5, (
        f"Expected 5 skills (aleph-plugin + aleph-skill + 3 shims), found {len(dirs)}: {[d.name for d in dirs]}"
    )


@pytest.mark.parametrize("skill_dir", SKILL_DIRS, ids=lambda p: p.name)
def test_skill_has_frontmatter(skill_dir):
    """Each SKILL.md has valid YAML frontmatter with 'name' and 'description'."""
    fm, _ = parse_frontmatter(skill_dir / "SKILL.md")
    assert fm is not None, f"{skill_dir.name}/SKILL.md has no frontmatter"
    assert "description" in fm, f"{skill_dir.name}/SKILL.md frontmatter missing 'description'"


def _assert_aleph_plugin_docs_hygiene_and_links(ap_dir: Path) -> None:
    """Assert every markdown doc under skills/aleph-plugin passes hygiene and link/anchor checks."""
    md_files = sorted(ap_dir.rglob("*.md"))
    assert md_files, f"No markdown files found under {ap_dir}"
    for p in md_files:
        txt = p.read_text(encoding="utf-8")
        _assert_public_hygiene(txt, label=str(p.relative_to(ap_dir)))
        _assert_markdown_links_resolve(p, txt)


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

    _assert_aleph_plugin_docs_hygiene_and_links(ap)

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
        (
            "drop --scoped from ic publish command",
            re.sub(r"(ic publish <[^>]+>) --scoped", r"\1", base_text),
        ),
        (
            "invert never unscoped to always unscoped",
            re.sub(r"\bnever unscoped\b", "always unscoped", base_text, flags=re.IGNORECASE),
        ),
    ]

    if doc_relpath == "SKILL.md":
        inversions.append(
            (
                "invert SKILL.md to unscoped ic publish and never --scoped",
                base_text.replace(
                    "with `ic publish <exact-version> --scoped` (never unscoped `ic publish`",
                    "with unscoped `ic publish <exact-version>` (never `--scoped`",
                    1,
                ),
            )
        )

    if doc_relpath == "SKILL-compact.md":
        inversions.append(
            (
                "invert Require --scoped to Omit --scoped",
                base_text.replace("Require `--scoped`", "Omit `--scoped`", 1),
            )
        )

    if is_reference:
        inversions.extend(
            [
                (
                    "invert guardrails heading to Avoid --scoped and prune prior caches",
                    base_text.replace(
                        "Use `--scoped` and keep prior cache directories intact",
                        "Avoid `--scoped`; prune prior cache directories",
                        1,
                    ),
                ),
                (
                    "prescribe pruning prior caches while keeping Use --scoped",
                    base_text.replace(
                        "Use `--scoped` and keep prior cache directories intact",
                        "Use `--scoped`; prune prior cache directories",
                        1,
                    ),
                ),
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


def test_aleph_plugin_mcp_cli_hygiene_and_link_planted_inversions(skills_dir, tmp_path):
    """Planted broken links or hygiene violations in references/mcp-cli.md MUST FAIL."""
    def clone_ap(case_name: str) -> Path:
        dest = tmp_path / case_name / "skills"
        shutil.copytree(skills_dir, dest)
        return dest / "aleph-plugin"

    baseline_ap = clone_ap("baseline")
    _assert_aleph_plugin_docs_hygiene_and_links(baseline_ap)

    ap = clone_ap("broken-link")
    mcp = ap / "references" / "mcp-cli.md"
    mcp.write_text(
        mcp.read_text(encoding="utf-8") + "\nSee [missing](nonexistent-mcp-guide.md).\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="Broken link"):
        _assert_aleph_plugin_docs_hygiene_and_links(ap)

    ap = clone_ap("hardcoded-home-path")
    mcp = ap / "references" / "mcp-cli.md"
    mcp.write_text(
        mcp.read_text(encoding="utf-8") + "\nExample: " + "/" + "home/alice/project\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="public hygiene"):
        _assert_aleph_plugin_docs_hygiene_and_links(ap)

    ap = clone_ap("hardcoded-loopback-url")
    mcp = ap / "references" / "mcp-cli.md"
    mcp.write_text(
        mcp.read_text(encoding="utf-8") + "\nExample: http://" + "localhost:3001/sse\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="public hygiene"):
        _assert_aleph_plugin_docs_hygiene_and_links(ap)


def test_aleph_skill_contract(skills_dir):
    """aleph-skill is self-contained, stays under budget, passes strict hygiene, and resolves all links."""
    ask = skills_dir / "aleph-skill"
    full = ask / "SKILL.md"
    compact = ask / "SKILL-compact.md"
    refs_dir = ask / "references"

    assert full.is_file() and compact.is_file() and refs_dir.is_dir()
    assert len(full.read_bytes()) <= 6144
    assert len(compact.read_bytes()) <= 2048

    for ref_name in ALEPH_SKILL_EXPECTED_REFERENCES:
        assert (refs_dir / ref_name).is_file(), (
            f"Missing self-contained reference in skills/aleph-skill/references/: {ref_name}"
        )

    for p in sorted(ask.rglob("*.md")):
        txt = p.read_text(encoding="utf-8")
        _assert_public_hygiene(txt, label=str(p.relative_to(ask)))
        assert "../skill/" not in txt, (
            f"Legacy '../skill/' cross-link remains in {p.relative_to(ask)}"
        )
        _assert_markdown_links_resolve(p, txt)

    tdd_ref = (refs_dir / "testing-skills-with-subagents.md").read_text(encoding="utf-8")
    assert "clavain:test-driven-development" not in tdd_ref, (
        "Stale clavain:test-driven-development reference in testing-skills-with-subagents.md"
    )
    assert "clavain:aleph-tdd" in tdd_ref, (
        "testing-skills-with-subagents.md must point to canonical clavain:aleph-tdd"
    )


def test_github_heading_slugs_collisions_and_bare_hashes():
    """Heading slugger matches github-slugger collision suffixes and ignores bare hash lines."""
    assert _github_heading_slugs("# Foo\n## Foo\n## Foo 1\n") == {
        "foo",
        "foo-1",
        "foo-1-1",
    }
    assert _github_heading_slugs("# Foo 1\n## Foo\n## Foo\n") == {
        "foo-1",
        "foo",
        "foo-2",
    }
    assert _github_heading_slugs("##\nNext paragraph\n## Real Heading\n") == {
        "real-heading",
    }


def test_aleph_skill_markdown_links_and_anchors(skills_dir):
    """Every relative markdown link and #anchor under skills/aleph-skill resolves, with negative controls."""
    ask = skills_dir / "aleph-skill"
    discovered_anchored: set[str] = set()
    for p in sorted(ask.rglob("*.md")):
        for target in _assert_markdown_links_resolve(p):
            if "#" in target:
                discovered_anchored.add(target)

    expected_anchored = {
        "#planted-inversion-test-rule",
        "references/audit-checklist.md#instruction-writing",
        "../SKILL.md#planted-inversion-test-rule",
        "testing-skills-with-subagents.md#1-replacement-action-in-rules",
    }
    assert expected_anchored <= discovered_anchored, (
        f"Anchored links were not all exercised: missing {expected_anchored - discovered_anchored}"
    )

    # Planted negative controls: broken path with #anchor and broken #anchor must FAIL.
    checklist = ask / "references" / "audit-checklist.md"
    checklist_txt = checklist.read_text(encoding="utf-8")
    broken_depth = checklist_txt.replace(
        "testing-skills-with-subagents.md#1-replacement-action-in-rules",
        "../testing-skills-with-subagents.md#1-replacement-action-in-rules",
    )
    assert broken_depth != checklist_txt
    with pytest.raises(AssertionError, match="Broken link"):
        _assert_markdown_links_resolve(checklist, broken_depth)

    broken_anchor = checklist_txt.replace(
        "#1-replacement-action-in-rules",
        "#nonexistent-heading-anchor",
    )
    assert broken_anchor != checklist_txt
    with pytest.raises(AssertionError, match="Broken anchor"):
        _assert_markdown_links_resolve(checklist, broken_anchor)

    full = ask / "SKILL.md"
    full_txt = full.read_text(encoding="utf-8")
    broken_local_anchor = full_txt.replace(
        "(#planted-inversion-test-rule)",
        "(#missing-local-heading)",
    )
    assert broken_local_anchor != full_txt
    with pytest.raises(AssertionError, match="Broken anchor"):
        _assert_markdown_links_resolve(full, broken_local_anchor)


def test_audit_checklist_rubric_counts(skills_dir):
    """Audit checklist Output Format rubric counts match checkbox counts, with negative control."""
    checklist = skills_dir / "aleph-skill" / "references" / "audit-checklist.md"
    text = checklist.read_text(encoding="utf-8")
    _assert_audit_checklist_rubric_counts(text)

    stale_rubric = text.replace(
        "Instruction Writing: {N}/7 pass",
        "Instruction Writing: {N}/6 pass",
        1,
    )
    assert stale_rubric != text
    with pytest.raises(AssertionError, match="Instruction Writing"):
        _assert_audit_checklist_rubric_counts(stale_rubric)


def test_planted_inversion_rule_and_negative_controls(skills_dir):
    """Planted-Inversion Test Rule preserves meaning and polarity, verified via planted inversions."""
    ask = skills_dir / "aleph-skill"
    targets = [
        (ask / "SKILL.md", "SKILL.md", "full"),
        (ask / "SKILL-compact.md", "SKILL-compact.md", "compact"),
        (ask / "references" / "audit-checklist.md", "audit-checklist.md", "checklist"),
    ]

    for path, label, doc_kind in targets:
        text = path.read_text(encoding="utf-8")
        _assert_planted_inversion_rule(text, label=label, doc_kind=doc_kind)

        mutations: list[tuple[str, str]] = [
            (
                "allow-keywords",
                re.sub(
                    r"(?:\*\*)?NEVER(?:\*\*)?\s+isolated\s+keyword\s+presence",
                    "MAY use isolated keyword presence",
                    text,
                    count=1,
                ),
            ),
            (
                "optional-clause",
                re.sub(
                    r"\bMUST\s+assert\s+the\b",
                    "MAY optionally assert the",
                    text,
                    count=1,
                ),
            ),
            (
                "flip-fail-to-pass",
                re.sub(
                    r"causes\s+the\s+test\s+to\s+(?:\*\*)?FAIL(?:\*\*)?",
                    "causes the test to PASS",
                    text,
                    count=1,
                ),
            ),
            (
                "negate-causes-fail",
                re.sub(
                    r"causes\s+the\s+test\s+to\s+(?:\*\*)?FAIL(?:\*\*)?",
                    "never causes the test to FAIL",
                    text,
                    count=1,
                ),
            ),
            (
                "need-not-include-control",
                re.sub(
                    r"\binclude\s+at\s+least\s+one\b",
                    "need not include at least one",
                    text,
                    count=1,
                    flags=re.IGNORECASE,
                ),
            ),
            (
                "without-proving",
                re.sub(
                    r"\bproving\s+that\b",
                    "without proving that",
                    text,
                    count=1,
                ),
            ),
            (
                "control-is-optional",
                re.sub(
                    r"causes\s+the\s+test\s+to\s+(?:\*\*)?FAIL(?:\*\*)?",
                    "causes the test to FAIL (this control is optional)",
                    text,
                    count=1,
                ),
            ),
            (
                "drop-control",
                re.sub(
                    r"\binclude\s+at\s+least\s+one\b",
                    "optionally skip",
                    text,
                    count=1,
                    flags=re.IGNORECASE,
                ),
            ),
            (
                "weaken-scope",
                re.sub(
                    r"safety,\s+authority,\s+or\s+fail-closed",
                    "cosmetic formatting",
                    text,
                    count=1,
                ),
            ),
            (
                "drop-whole-rule-clause",
                text.replace(
                    "(whole rule, polarity, or forbidden inverse)",
                    "(polarity or forbidden inverse)",
                    1,
                ),
            ),
        ]

        if doc_kind in ("full", "checklist"):
            mutations.append(
                (
                    "narrow-test-scope",
                    re.sub(
                        r"\bevery\s+structural\s+or\s+eval\s+test\b",
                        "optional manual checks",
                        text,
                        count=1,
                        flags=re.IGNORECASE,
                    ),
                )
            )

        if doc_kind == "full":
            mutations.extend(
                [
                    (
                        "invert-enforce-meaning",
                        text.replace(
                            "MUST enforce the rule's meaning, not token presence",
                            "MUST enforce token presence, not the rule's meaning",
                            1,
                        ),
                    ),
                    (
                        "skip-audit-verify",
                        text.replace(
                            "verify guardrail tests against this rule",
                            "skip guardrail tests against this rule",
                            1,
                        ),
                    ),
                ]
            )

        if doc_kind == "checklist":
            mutations.extend(
                [
                    (
                        "pass-keyword-only-checklist",
                        text.replace(
                            "FAIL if only keyword checks exist",
                            "PASS if only keyword checks exist",
                            1,
                        ),
                    ),
                    (
                        "skip-even-with-guardrails",
                        text.replace(
                            "SKIP if the skill has no safety, authority, or fail-closed guardrails",
                            "SKIP even if the skill has safety, authority, or fail-closed guardrails",
                            1,
                        ),
                    ),
                ]
            )

        if doc_kind in ("full", "compact"):
            mutations.append(
                (
                    "drop-inversion-example",
                    text.replace(
                        "turning a prohibition into permission",
                        "reordering headings",
                        1,
                    ),
                )
            )

        for name, mutated in mutations:
            assert mutated != text, f"{label}: mutation '{name}' was a no-op"
            with pytest.raises(AssertionError):
                _assert_planted_inversion_rule(
                    mutated, label=label, doc_kind=doc_kind
                )


def test_unified_coexistence_and_compact_manifests(project_root, plugin_json):
    """Both aleph-plugin and aleph-skill coexist cleanly in interplug with zero collisions and synced compact manifests."""
    _assert_canonical_skills_coexistence(project_root, plugin_json)


def test_unified_coexistence_and_compact_manifests_planted_inversions(
    project_root, plugin_json, tmp_path
):
    """Planted inversions breaking coexistence, collision safety, or compact manifests MUST FAIL."""
    def clone_fixture(case_name: str) -> tuple[Path, dict]:
        case_root = tmp_path / case_name
        shutil.copytree(project_root / "skills", case_root / "skills")
        return case_root, copy.deepcopy(plugin_json)

    # Verify clean cloned fixture passes baseline before running mutations.
    base_root, base_manifest = clone_fixture("baseline")
    _assert_canonical_skills_coexistence(base_root, base_manifest)

    # 1. Remove aleph-skill from plugin.json skills registry
    root, pj = clone_fixture("drop-aleph-skill-registration")
    pj["skills"] = [s for s in pj["skills"] if s != "./skills/aleph-skill"]
    with pytest.raises(AssertionError, match="aleph-skill"):
        _assert_canonical_skills_coexistence(root, pj)

    # 2. Delete skills/aleph-skill directory from disk
    root, pj = clone_fixture("delete-aleph-skill-dir")
    shutil.rmtree(root / "skills" / "aleph-skill")
    with pytest.raises(AssertionError, match="missing on disk"):
        _assert_canonical_skills_coexistence(root, pj)

    # 3. Unregistered orphan skill directory on disk
    root, pj = clone_fixture("orphan-skill-dir")
    orphan = root / "skills" / "orphan-skill"
    orphan.mkdir()
    (orphan / "SKILL.md").write_text(
        "---\nname: orphan-skill\ndescription: Orphan.\n---\n",
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="unregistered"):
        _assert_canonical_skills_coexistence(root, pj)

    # 4. Frontmatter skill name collision between aleph-skill and aleph-plugin
    root, pj = clone_fixture("frontmatter-name-collision")
    ask_md = root / "skills" / "aleph-skill" / "SKILL.md"
    ask_md.write_text(
        ask_md.read_text(encoding="utf-8").replace("name: aleph-skill", "name: aleph-plugin", 1),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="collision"):
        _assert_canonical_skills_coexistence(root, pj)

    # 5. Skill directory vs commands/<stem>.md collision
    root, pj = clone_fixture("command-stem-collision")
    (root / "commands").mkdir()
    (root / "commands" / "aleph-skill.md").write_text("# colliding command\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="command stem collision"):
        _assert_canonical_skills_coexistence(root, pj)

    # 6. Stale aleph-skill compact manifest after SKILL.md edit
    root, pj = clone_fixture("stale-aleph-skill-manifest")
    ask_md = root / "skills" / "aleph-skill" / "SKILL.md"
    ask_md.write_text(ask_md.read_text(encoding="utf-8") + "\n<!-- drift -->\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="out of sync"):
        _assert_canonical_skills_coexistence(root, pj)

    # 7. Stale aleph-skill compact manifest after references/*.md edit
    root, pj = clone_fixture("stale-aleph-skill-ref-manifest")
    chk = root / "skills" / "aleph-skill" / "references" / "audit-checklist.md"
    chk.write_text(chk.read_text(encoding="utf-8") + "\n<!-- drift -->\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="out of sync"):
        _assert_canonical_skills_coexistence(root, pj)

    # 8. Missing reference entry in aleph-skill .skill-compact-manifest.json
    root, pj = clone_fixture("missing-manifest-key")
    mpath = root / "skills" / "aleph-skill" / ".skill-compact-manifest.json"
    mdata = json.loads(mpath.read_text(encoding="utf-8"))
    mdata.pop("official-spec.md")
    mpath.write_text(json.dumps(mdata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="out of sync"):
        _assert_canonical_skills_coexistence(root, pj)

    # 9. Tampered aleph-plugin compact manifest SHA-256
    root, pj = clone_fixture("stale-aleph-plugin-manifest")
    mpath = root / "skills" / "aleph-plugin" / ".skill-compact-manifest.json"
    mdata = json.loads(mpath.read_text(encoding="utf-8"))
    mdata["SKILL.md"] = "0" * 64
    mpath.write_text(json.dumps(mdata, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="out of sync"):
        _assert_canonical_skills_coexistence(root, pj)

    # 10. Stale cross-plugin boundary pointer in aleph-plugin/SKILL.md
    root, pj = clone_fixture("stale-interskill-pointer")
    ap_md = root / "skills" / "aleph-plugin" / "SKILL.md"
    ap_md.write_text(
        ap_md.read_text(encoding="utf-8").replace("interplug:aleph-skill", "interskill:aleph-skill"),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="interplug:aleph-skill"):
        _assert_canonical_skills_coexistence(root, pj)

    # 11. Legacy ../skill/ cross-directory path injected into aleph-skill/SKILL.md
    root, pj = clone_fixture("legacy-parent-skill-path")
    ask_md = root / "skills" / "aleph-skill" / "SKILL.md"
    ask_md.write_text(
        ask_md.read_text(encoding="utf-8").replace(
            "references/official-spec.md", "../skill/references/official-spec.md", 1
        ),
        encoding="utf-8",
    )
    with pytest.raises(AssertionError, match="../skill/"):
        _assert_canonical_skills_coexistence(root, pj)
