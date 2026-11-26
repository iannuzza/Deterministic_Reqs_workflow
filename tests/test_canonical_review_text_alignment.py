import csv
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from generate_stage2_specs import (
    _prefill_mapping_allocations,
    _resolve_canonical_review_text_overrides,
    _write_mapping_workbook,
)
from mapping_review_sync import mapping_review_pair_is_synced, sync_mapping_workbook_to_csv


SNAPSHOT_ID = "snap-demo"
HEADER = "requirement_id,requirement_statement,generated_block_paragraph_preview,review_decision\n"


class CanonicalReviewTextAlignmentTests(unittest.TestCase):
    def test_sync_rejects_changed_text_but_accepts_decision_only(self):
        original = HEADER + "R1,Complete text ,Preview: Complete text ,pending_review\n"
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.csv"
            for case in ("workbook_only", "csv_only", "both", "decision_only"):
                with self.subTest(case=case):
                    path.write_text(original, encoding="utf-8")
                    workbook_path = _write_mapping_workbook(path)
                    workbook = load_workbook(workbook_path)
                    sheet = workbook["Architecture Mapping Review"]
                    sheet["D2"] = "approved"
                    if case in {"workbook_only", "both"}:
                        sheet["B2"] = "Complete"
                    if case in {"csv_only", "both"}:
                        path.write_text(original.replace(",Complete text ,", ",Complete,"), encoding="utf-8")
                    workbook.save(workbook_path)
                    workbook.close()

                    if case == "decision_only":
                        self.assertEqual(sync_mapping_workbook_to_csv(workbook_path, path), 1)
                        self.assertTrue(mapping_review_pair_is_synced(workbook_path, path))
                        self.assertIn(",Complete text ,Preview: Complete text ,approved", path.read_text())
                    else:
                        before = (path.read_bytes(), workbook_path.read_bytes())
                        for check in (mapping_review_pair_is_synced, sync_mapping_workbook_to_csv):
                            with self.assertRaisesRegex(ValueError, "possible truncation for R1, requirement_statement"):
                                check(workbook_path, path)
                        self.assertEqual((path.read_bytes(), workbook_path.read_bytes()), before)

    def test_export_rejects_overlong_preview(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.csv"
            path.write_text(HEADER + f"R1,Complete text,{'x' * 32768},pending_review\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "C2 .*generated_block_paragraph_preview.*32768"):
                _write_mapping_workbook(path)
            self.assertFalse(path.with_suffix(".xlsx").exists())

    def test_only_unique_linked_strict_prefix_is_overridden(self):
        rows = [
            {
                "source_req_id": source_id,
                "canonical_id": canonical_id,
                "revision_id": f"{canonical_id}:r2",
                "requirement_statement": text,
            }
            for source_id, canonical_id, text in (
                ("R1", "can-1", "Read the sensor every second."),
                ("R2", "can-2", "Read the sensor"),
                ("R3", "can-3", "Sample the sensor."),
                ("R4", "can-4", "Read the sensor every second."),
                ("R5", "can-5", "Read the sensor every second."),
                ("R5", "can-6", "Read the sensor twice per second."),
            )
        ]
        snapshot = SimpleNamespace(
            rows=rows,
            source_links={row["canonical_id"]: [row["source_req_id"]] for row in rows if row["source_req_id"] != "R4"},
        )
        requirements = [
            {"source_req_id": f"R{i}", "requirement_statement": "Read the sensor"}
            for i in range(1, 6)
        ]
        with tempfile.TemporaryDirectory() as directory, patch(
            "generate_stage2_specs.resolve_complete_authoritative_input",
            return_value=(snapshot, {"selected_snapshot_id": SNAPSHOT_ID}),
        ) as resolve:
            root = Path(directory)
            overrides = _resolve_canonical_review_text_overrides(root, requirements, SNAPSHOT_ID)
            resolve.assert_called_once_with(root, "stage2", project_id=root.name, snapshot_id=SNAPSHOT_ID)
        self.assertEqual(overrides, {
            "R1": {
                "requirement_statement": "Read the sensor every second.",
                "canonical_requirement_id": "can-1",
                "canonical_revision_id": "can-1:r2",
                "snapshot_id": SNAPSHOT_ID,
            },
        })

    def test_changed_text_requires_review_once_and_preserves_notes(self):
        generated = {
            "requirement_id": "R1",
            "requirement_statement": "Read the sensor every second.",
            "candidate_block": "Sampler",
            "source": "sensor-demo.pdf",
            "review_decision": "pending_review",
            "approved_classification": "Digital",
            "approved_block": "Sampler",
            "allocation_class": "block_local_digital",
            "owning_target": "Digital IPOS",
            "allocation_rationale": "Owns sampling",
            "lineage_mode": "normal_hierarchical",
            "source_origin_req_ids": "R1",
            "hierarchy_parent_req_ids": "",
            "lineage_candidate_parent_req_ids": "",
            "owning_domain": "digital",
            "reviewer_notes": "",
            "prior_review_decision": "",
            "canonical_text_snapshot_id": SNAPSHOT_ID,
            "canonical_text_revision_id": "can-1:r2",
        }
        prior = dict(generated, requirement_statement="Read the sensor", review_decision="approved", reviewer_notes="Keep")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.csv"
            for expected in ("pending_review", "approved"):
                with path.open("w", encoding="utf-8", newline="") as handle:
                    writer = csv.DictWriter(handle, fieldnames=list(generated))
                    writer.writeheader()
                    writer.writerow(generated)
                _prefill_mapping_allocations(path, {"R1": prior}, {})
                with path.open(encoding="utf-8", newline="") as handle:
                    actual = next(csv.DictReader(handle))
                self.assertEqual(actual["review_decision"], expected)
                self.assertEqual(actual["prior_review_decision"], "approved")
                self.assertEqual(actual["reviewer_notes"], "Keep")
                prior = dict(actual, review_decision="approved")
