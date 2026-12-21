"""Contract tests for optional Intermesh authoring integration."""

from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]


def _assert_intermesh_optional_nonblocking(text: str, *, label: str) -> None:
    """Assert Intermesh validation is strictly optional and skips rather than blocking/failing."""
    assert "command -v intermesh" in text, f"{label}: must probe command -v intermesh"
    assert "intermesh manifest validate" in text, f"{label}: must invoke intermesh manifest validate"
    assert "If Intermesh is unavailable" in text, f"{label}: must handle unavailable Intermesh"
    assert re.search(
        r"If Intermesh is unavailable,\s*(?:skip\s+manifest\s+validation|mark\s+manifest\s+validation\s+`?SKIP`?)\b"
        r"[^\n]{0,80}\brather\s+than\s+(?:blocking|WARN/FAIL)\b",
        text,
    ), f"{label}: unavailable Intermesh must skip rather than blocking or failing"


class IntermeshOptionalIntegrationTests(unittest.TestCase):
    def test_create_skill_offers_optional_manifest_validation(self) -> None:
        text = (ROOT / "skills" / "aleph-skill" / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("command -v intermesh", text)
        self.assertIn("intermesh manifest validate", text)
        self.assertIn("If Intermesh is unavailable", text)
        _assert_intermesh_optional_nonblocking(text, label="SKILL.md")

    def test_audit_reports_manifest_findings_without_requiring_intermesh(self) -> None:
        text = (ROOT / "skills" / "aleph-skill" / "references" / "audit-checklist.md").read_text(encoding="utf-8")
        self.assertIn("command -v intermesh", text)
        self.assertIn("intermesh manifest validate", text)
        self.assertIn("If Intermesh is unavailable", text)
        _assert_intermesh_optional_nonblocking(text, label="audit-checklist.md")

    def test_intermesh_optional_planted_inversion_controls(self) -> None:
        skill_text = (ROOT / "skills" / "aleph-skill" / "SKILL.md").read_text(encoding="utf-8")
        blocking_skill = skill_text.replace(
            "skip manifest validation with a brief note rather than blocking",
            "block authoring until Intermesh is installed",
            1,
        )
        self.assertNotEqual(blocking_skill, skill_text)
        with self.assertRaises(AssertionError):
            _assert_intermesh_optional_nonblocking(blocking_skill, label="SKILL.md (inverted)")

        checklist_text = (ROOT / "skills" / "aleph-skill" / "references" / "audit-checklist.md").read_text(encoding="utf-8")
        failing_checklist = checklist_text.replace(
            "mark manifest validation `SKIP` rather than WARN/FAIL",
            "mark manifest validation `FAIL` rather than SKIP",
            1,
        )
        self.assertNotEqual(failing_checklist, checklist_text)
        with self.assertRaises(AssertionError):
            _assert_intermesh_optional_nonblocking(failing_checklist, label="audit-checklist.md (inverted)")


if __name__ == "__main__":
    unittest.main()
