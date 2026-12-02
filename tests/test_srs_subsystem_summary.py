import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import test_responsibility_synthesis as responsibility_tests
from spec_document_contract import apply_clean_document_presentation, publication_text_is_accounted
from workflow_routing import (
    compose_deterministic_srs_summary, compose_srs_support_content,
    load_srs_subsystem_summary, validate_srs_subsystem_summary,
)


class SRSSubsystemSummaryTests(unittest.TestCase):
    def test_missing_summary_diagnostics_stay_out_of_publication(self):
        evidence = {**self.evidence, "shared_records": []}
        gaps = [compose_deterministic_srs_summary(evidence, section=section)["gaps"][0]
                for section in ("3", "5")]
        self.assertNotEqual(*gaps)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "srs.md"
            rendered = "\n".join(apply_clean_document_presentation(
                ["# SRS", *(f"- {gap}" for gap in gaps)], path, "SRS",
            ))
            audit = json.loads(path.with_name("descriptive_publication_audit.json").read_text(encoding="utf-8"))
        self.assertEqual(rendered.strip(), "# SRS")
        for gap in gaps:
            self.assertTrue(publication_text_is_accounted(gap, rendered, "", audit))

    def setUp(self):
        helper = responsibility_tests.ResponsibilitySynthesisTests()
        self.evidence = {**helper.evidence(), "document": "SRS"}
        self.evidence["shared_records"] = list(helper.projected(
            "The digital domain includes Cedar and Maple.", "SRS", "Overview"))
        self.summary = compose_deterministic_srs_summary(self.evidence)

    def test_source_summary_is_materialized_with_its_derivation(self):
        validate_srs_subsystem_summary(self.summary, self.evidence)
        self.assertTrue(self.summary["paragraphs"])
        sections, audit = compose_srs_support_content(
            "Synthetic", self.summary["snapshot_id"], [], [], [], subsystem_summary=self.summary)
        self.assertEqual(sections["5"], self.summary["paragraphs"])
        self.assertEqual(list(sections).index("5") + 1, list(sections).index("5.1"))
        units = [row for row in audit["units"] if row["section"] == "5"]
        self.assertEqual([row["text"] for row in units], self.summary["paragraphs"])
        records = {row["record_id"]: row for row in audit["records"]}
        for unit in units:
            record = records[unit["source_record_ids"][0]]
            self.assertIn("shared deterministic SRS source-meaning composer", record["provenance"])
            self.assertEqual(json.loads(record["text"])["summary"]["derivation"],
                             "deterministic_source_bound_prose_v1")

    def test_preapproved_or_forged_paragraphs_cannot_replace_source_derivation(self):
        external = {**copy.deepcopy(self.summary), "paragraphs": ["Externally authored technical prose."]}
        with self.assertRaisesRegex(ValueError, "reproducible"):
            validate_srs_subsystem_summary(external, self.evidence)
        external.pop("derivation")
        external["review"] = {"decision": "accepted", "accepted_at": "2026", "scope": "Reviewed"}
        with self.assertRaisesRegex(ValueError, "Prewritten"):
            validate_srs_subsystem_summary(external, self.evidence)
        with self.assertRaisesRegex(ValueError, "Prewritten"):
            compose_srs_support_content("Synthetic", external["snapshot_id"], [], [], [],
                                        subsystem_summary=external)

    def test_system_and_digital_sections_have_independent_reproducible_bindings(self):
        overview = compose_deterministic_srs_summary(self.evidence, section="3")
        validate_srs_subsystem_summary(overview, self.evidence, section="3")
        with self.assertRaises(ValueError):
            validate_srs_subsystem_summary(overview, self.evidence, section="5")
        sections, _ = compose_srs_support_content(
            "Synthetic", self.summary["snapshot_id"], [], [], [], subsystem_summary=self.summary,
            system_overview_summary=overview)
        self.assertEqual(sections["3"], overview["paragraphs"])
        self.assertEqual(sections["5"], self.summary["paragraphs"])
        changed = {**overview, "snapshot_id": "other"}
        with self.assertRaises(ValueError):
            compose_srs_support_content("Synthetic", self.summary["snapshot_id"], [], [], [],
                                        system_overview_summary=changed)

    def test_loader_never_reads_old_project_prose_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "templates").mkdir()
            (root / "config").mkdir()
            template = root / "templates" / "SRS_gen_AI_template_prompt.md"
            template.write_text(
                "```yaml srs-document-contract\nversion: 1\ndocument_type: SRS\n"
                "system_overview_summary: deterministic_source_bound_prose_v1\n"
                "subsystem_summary: deterministic_source_bound_prose_v1\n```\n", encoding="utf-8")
            (root / "config" / "srs_system_overview_summary.json").write_text("NOT JSON", encoding="utf-8")
            (root / "config" / "srs_digital_subsystem_summary.json").write_text("NOT JSON", encoding="utf-8")
            contract = Mock()
            contract.synthesis_evidence.return_value = self.evidence
            with patch("validate_downstream_coherence.resolve_downstream_contract", return_value=contract):
                self.assertEqual(load_srs_subsystem_summary(root, self.summary["snapshot_id"]), self.summary)
                expected = compose_deterministic_srs_summary(self.evidence, section="3")
                self.assertEqual(load_srs_subsystem_summary(root, self.summary["snapshot_id"], section="3"), expected)
                (root / "config" / "srs_digital_subsystem_summary.json").unlink()
                self.assertEqual(load_srs_subsystem_summary(root, self.summary["snapshot_id"]), self.summary)
                with self.assertRaises(ValueError):
                    load_srs_subsystem_summary(root, self.summary["snapshot_id"], section="4")

    def test_missing_supported_source_meaning_is_a_gap_not_fallback_prose(self):
        evidence = {**self.evidence, "shared_records": []}
        summary = compose_deterministic_srs_summary(evidence)
        self.assertEqual(summary["paragraphs"], [])
        self.assertTrue(summary["gaps"])
        validate_srs_subsystem_summary(summary, evidence)
        sections, audit = compose_srs_support_content(
            "Synthetic", summary["snapshot_id"], [], [], [], subsystem_summary=summary)
        self.assertEqual(sections["5"], [])
        self.assertTrue(any("No supported source-derived" in finding for finding in audit["review_findings"]))

    def test_old_callers_do_not_invent_a_summary(self):
        sections, _ = compose_srs_support_content("Synthetic", "snapshot", [], [], [])
        self.assertEqual(sections["3"], [])
        self.assertEqual(sections["5"], [])


if __name__ == "__main__":
    unittest.main()
