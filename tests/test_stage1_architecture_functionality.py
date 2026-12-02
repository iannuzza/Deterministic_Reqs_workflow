import sys
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import generate_stage1_requirements as stage1


class Stage1ArchitectureFunctionalityTests(unittest.TestCase):
    def test_complete_table_id_belongs_to_its_row_not_the_adjacent_header(self):
        lines = ["Table 1: Setup settings", "Parameter Value Requirement ID", "Sample period 10 ms DEMO121"]
        with patch.object(stage1, "TABLE_REQID_RE", re.compile(r"(?P<reqid>DEMO\d+)")):
            header = stage1._extract_table_spec_candidates(lines, 1, 3, 2, lines[1], True, True)
            row = stage1._extract_table_spec_candidates(lines, 2, 3, 3, lines[2], True, True)
        self.assertEqual(header, [])
        self.assertEqual([(item.source_req_id, item.statement) for item in row], [
            ("DEMO121", "Sample period 10 ms"),
        ])

    def test_tagged_recovery_is_local_and_requires_current_source_tag(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            path = root / "config" / "stage1_tagged_recoveries.local.json"
            path.parent.mkdir()
            self.assertEqual(stage1._load_approved_tagged_recoveries(root), {})
            path.write_text(json.dumps({"approved_statements": {
                "DEMOREQ100": "The example control shall retain its selected mode."
            }}), encoding="utf-8")
            recovered = stage1._load_approved_tagged_recoveries(root)
            page = root / "page.txt"
            page.write_text("[DEMOREQ100] Requirement:", encoding="utf-8")
            with patch.object(stage1, "APPROVED_TAGGED_SOURCE_REQUIREMENT_STATEMENTS", recovered):
                candidates = []
                with self.assertRaisesRegex(ValueError, "no source tag"):
                    stage1._add_missing_approved_tagged_candidates(candidates, [])
                for _ in range(2):
                    stage1._add_missing_approved_tagged_candidates(candidates, [(7, page, "synthetic")])
                self.assertEqual(len(candidates), 1)
                self.assertEqual(candidates[0].statement, recovered["DEMOREQ100"])
                self.assertIn("DEMOREQ100", candidates[0].source_req_id)
            path.write_text('{"approved_statements":{"DEMOREQ100":""}}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Invalid or duplicate"):
                stage1._load_approved_tagged_recoveries(root)

    def test_parameter_cells_do_not_absorb_description_on_the_same_wrapped_line(self):
        lines = [
            "Generic name                 Type      Value",
            "                                                  Time before [TEST_REQ_001]",
            "                                                    the next",
            "timeout_count                          1200         read. If timeout",
            "                                                    expires, stop.",
            "Table 3: Parameters",
        ]
        pattern = re.compile(r"(?P<reqid>TEST_REQ_\d+)")
        with patch.object(stage1, "TABLE_REQID_RE", pattern):
            buffered = stage1._buffer_inline_parameter_row(lines, 1, "TEST_REQ_001")
        self.assertIsNotNone(buffered)
        self.assertEqual(buffered[0], "timeout_count 1200: Time before the next read. If timeout expires, stop.")

    def test_inline_parameter_id_keeps_complete_wrapped_row_and_native_fields(self):
        lines = [
            "Generic name                 Type      Value",
            "                                                  To select if the [TEST_REQ_001]",
            "                                                    interface is A",
            "                                                    or B.",
            'mode_sel                              "a_b"',
            "                                                    Suggested: a_b",
            "                                                  Next setting [TEST_REQ_002]",
            "                                                    unrelated content.",
            "Table 3: Interface Parameters",
        ]
        pattern = re.compile(r"(?P<reqid>TEST_REQ_\d+)")
        with patch.object(stage1, "TABLE_REQID_RE", pattern), \
                patch.object(stage1, "TAGGED_REQID_FALLBACK_RE", pattern), \
                patch.object(stage1, "TAGGED_SOURCE_MODE", True):
            rows = stage1._extract_explicit_reqid_row_candidates(lines, 9, True, True)
        first = next(row for row in rows if row.source_req_id == "TEST_REQ_001")
        self.assertEqual(
            first.statement,
            'mode_sel "a_b": To select if the interface is A or B. Suggested: a_b',
        )
        self.assertIn("lines[2,3,4,5,6]", first.note)
        self.assertNotIn("Next setting", first.statement)
        self.assertNotIn("unrelated", first.statement)

    def test_split_tagged_header_preserves_page_line_indices(self):
        lines = ["[TEST_REQ_", "001] Requirement The controller shall retain configuration.", "[End]", "Trailing source text."]
        normalized = stage1._normalize_tagged_header_lines(lines)
        self.assertEqual(len(normalized), len(lines))
        self.assertEqual(normalized[1], "")
        self.assertEqual(normalized[2:], lines[2:])
        self.assertEqual(lines[0], "[TEST_REQ_")
        self.assertEqual(stage1._normalize_tagged_header_lines(normalized), normalized)

    def test_tagged_extraction_after_split_header_keeps_original_indices(self):
        lines = [
            "[TEST_REQ_",
            "001] Requirement The controller shall retain configuration.",
            "[End]",
            "[TEST_REQ_002] Requirement The sensor shall sample the input.",
            "[End]",
            "Trailing source text.",
        ]
        pattern = re.compile(r"^\[(?P<reqid>TEST_REQ_\d+)\]\s*Requirement\s*(?P<body>.*)$")
        with patch.object(stage1, "REQ_ID_TAGGED_START_RE", pattern), \
                patch.object(stage1, "TAG_TERMINATOR", "[End]"):
            first, consumed = stage1._extract_tagged_reqid_candidate(lines, 0, 7)
            self.assertEqual(first.source_req_id, "TEST_REQ_001")
            self.assertEqual(first.statement, "The controller shall retain configuration.")
            self.assertEqual(consumed, 2)
            second, consumed = stage1._extract_tagged_reqid_candidate(lines, consumed + 1, 7)
            self.assertEqual(second.source_req_id, "TEST_REQ_002")
            self.assertEqual(second.statement, "The sensor shall sample the input.")
            self.assertEqual(second.source, "Paragraph 004 (page 7)")
            self.assertEqual(consumed, 4)
            trailing, consumed = stage1._extract_tagged_reqid_candidate(lines, consumed + 1, 7)
            self.assertIsNone(trailing)
            self.assertEqual(consumed, 5)

    def test_missing_terminator_stops_before_next_tagged_requirement(self):
        lines = [
            "[TEST_REQ_001] Requirement: The user shall configure the slot duration.",
            "2. SELECT CHANNEL:",
            "[TEST_REQ_002] Requirement: The user shall select the active channel.",
            "[End]",
        ]
        pattern = re.compile(r"^\[(?P<reqid>TEST_REQ_\d+)\]\s*Requirement:\s*(?P<body>.*)$")
        with patch.object(stage1, "REQ_ID_TAGGED_START_RE", pattern), \
                patch.object(stage1, "TAG_TERMINATOR", "[End]"):
            first, consumed = stage1._extract_tagged_reqid_candidate(lines, 0, 7)
            self.assertEqual(first.statement, "The user shall configure the slot duration.")
            self.assertEqual(consumed, 1)
            second, consumed = stage1._extract_tagged_reqid_candidate(lines, consumed + 1, 7)
            self.assertEqual(second.source_req_id, "TEST_REQ_002")
            self.assertEqual(second.statement, "The user shall select the active channel.")
            self.assertEqual(consumed, 3)

    def test_missing_terminator_preserves_body_until_split_next_page_header(self):
        lines = [
            "[TEST_REQ_001] Requirement: The user shall configure each frame:",
            "1.1 PARAMETERS:",
            "The user shall set the sampling period.",
        ]
        continuation = [
            "The user shall set the gain.",
            "2. SELECT CHANNEL:",
            "[TEST_REQ_",
            "002] Requirement: The user shall select the active channel.",
            "[End]",
        ]
        pattern = re.compile(r"^\[(?P<reqid>TEST_REQ_\d+)\]\s*Requirement:\s*(?P<body>.*)$")
        with patch.object(stage1, "REQ_ID_TAGGED_START_RE", pattern), \
                patch.object(stage1, "TAG_TERMINATOR", "[End]"):
            candidate, consumed = stage1._extract_tagged_reqid_candidate(lines, 0, 7, continuation)
            self.assertIn("1.1 PARAMETERS:", candidate.statement)
            self.assertIn("The user shall set the gain.", candidate.statement)
            self.assertNotIn("SELECT CHANNEL", candidate.statement)
            self.assertNotIn("TEST_REQ_002", candidate.statement)
            self.assertEqual(consumed, 4)

    def test_missing_terminator_stops_at_next_section_preserving_child_content(self):
        lines = [
            "1. FRAME CONFIGURATION:",
            "[TEST_REQ_001] Requirement: The user shall configure each frame:",
            "1.1 PARAMETERS:",
            "1. The user shall set the sampling period.",
        ]
        continuation = [
            "The user shall set the gain.",
            "2. UNRELATED SECTION",
            "Unrelated controller architecture and register descriptions.",
        ]
        pattern = re.compile(r"^\[(?P<reqid>TEST_REQ_\d+)\]\s*Requirement:\s*(?P<body>.*)$")
        with patch.object(stage1, "REQ_ID_TAGGED_START_RE", pattern), \
                patch.object(stage1, "TAG_TERMINATOR", "[End]"):
            candidate, consumed = stage1._extract_tagged_reqid_candidate(lines, 1, 7, continuation)
            self.assertIn("1.1 PARAMETERS:", candidate.statement)
            self.assertIn("1. The user shall set the sampling period.", candidate.statement)
            self.assertIn("The user shall set the gain.", candidate.statement)
            self.assertNotIn("UNRELATED", candidate.statement)
            self.assertNotIn("Unrelated controller", candidate.statement)
            self.assertEqual(consumed, 4)

    def test_power_concept_is_detected_deterministically(self):
        self.assertTrue(stage1.POWER_MANAGEMENT_CONCEPT_RE.search("retention domain"))
        self.assertTrue(stage1.POWER_MANAGEMENT_CONCEPT_RE.search("power island"))
        self.assertFalse(stage1.POWER_MANAGEMENT_CONCEPT_RE.search("sensor calibration"))

    def test_configured_power_owner_does_not_invent_a_block(self):
        self.assertEqual(
            stage1._configured_power_management_owner(
                {"Digital Controller": ["controller"], "Unassigned": []}
            ),
            "",
        )
        self.assertEqual(
            stage1._configured_power_management_owner(
                {"Power Management Unit": [], "Unassigned": []}
            ),
            "Power Management Unit",
        )

    def test_full_spec_function_sentence_keeps_source_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            text_path = Path(directory) / "page.txt"
            text_path.write_text(
                "The power domain controls retention behavior and isolation.\n",
                encoding="utf-8",
            )
            candidates = stage1._extract_functional_sentence_candidates(
                text_path.read_text(encoding="utf-8").splitlines(), 7
            )
        self.assertEqual(len(candidates), 1)
        self.assertEqual(candidates[0].source, "Paragraph 001 (page 7)")
        self.assertIn("power domain", candidates[0].statement.lower())

    def test_architecture_capability_definition_is_detected(self):
        statement = "The sensor hub subsystem provides trigger control and data collection."
        self.assertTrue(stage1._looks_like_architecture_capability(statement))
        self.assertFalse(stage1._looks_like_architecture_capability("This document describes the project."))


if __name__ == "__main__":
    unittest.main()