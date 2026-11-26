import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import stage1_descriptive_evidence as evidence
from descriptive_text_origin import text_hash


class SourceRevisionReviewPreservationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.context = {
            "source_spec_id": "spec-original", "source_revision_id": "rev-original",
            "source_file": "specs/device.pdf", "source_sha256": "a" * 64,
            "page_texts": ["Native unchanged source paragraph."],
        }
        self.original = {
            "record_id": "original-review", "statement": self.context["page_texts"][0],
            "source_spec_id": "spec-original", "source_revision_id": "rev-original",
            "content_sha256": text_hash(self.context["page_texts"][0]),
            "source_spans_json": json.dumps([{"text_file": "device_p001.txt", "page": 1}]),
            "review_decision": "pending", "mapped_block": "Reviewed Block", "domain": "digital",
            "origin_status": "BLOCKED_UNVERIFIED_SOURCE",
            "origin_gap": "Retained record has no unique registered source/revision.",
            "previous_review_json": json.dumps({
                "review_decision": "approved", "mapped_block": "Reviewed Block",
                "domain": "digital", "review_rationale": "Human decision", "required_for_review": False,
            }),
        }

    def test_unchanged_review_recovers_only_after_exact_same_source_replay(self):
        restored = evidence.refresh_cached_descriptive_records(
            self.root, [self.original], [], contexts=[self.context],
        )[0]
        self.assertEqual(restored["review_decision"], "approved")
        self.assertEqual(restored["review_rationale"], "Human decision")
        self.assertEqual(restored["statement"], self.original["statement"])
        self.assertEqual(restored["source_revision_id"], "rev-original")
        self.assertEqual(restored["origin_status"], "VERIFIED_CACHED_NATIVE_TEXT")
        self.assertIn("verified_origin", (self.root / "artifacts/stage1_specs/source_context_revision_audit.jsonl").read_text())

    def test_changed_text_cannot_recover_approval_and_prior_human_history_is_retained(self):
        changed = dict(self.original, statement="Unsupported changed text.")
        changed["content_sha256"] = text_hash(changed["statement"])
        retained = evidence.refresh_cached_descriptive_records(
            self.root, [changed], [], contexts=[self.context],
        )[0]
        self.assertEqual(retained["review_decision"], "pending")
        self.assertEqual(retained["origin_status"], "BLOCKED_UNVERIFIED_SOURCE")
        self.assertEqual(retained["previous_review_json"], self.original["previous_review_json"])

    def test_only_untouched_machine_candidates_from_non_document_revisions_are_retired(self):
        machine = dict(self.original, record_id="machine", source_revision_id="extension",
                       mapped_block="", domain="", review_rationale="", approved_uses_json="[]",
                       previous_review_json="")
        human = dict(machine, record_id="human", mapped_block="Human Choice")
        with patch.object(evidence, "_source_table_extension_revisions", return_value={"extension"}):
            retained = evidence.refresh_cached_descriptive_records(
                self.root, [machine, human], [], contexts=[self.context],
            )
        self.assertEqual([row["record_id"] for row in retained], ["human"])
        self.assertEqual(retained[0]["mapped_block"], "Human Choice")
        audit = (self.root / "artifacts/stage1_specs/source_context_revision_audit.jsonl").read_text()
        self.assertIn("retired_non_document_revision_candidate", audit)
        self.assertIn('"record_id": "machine"', audit)


if __name__ == "__main__":
    unittest.main()
