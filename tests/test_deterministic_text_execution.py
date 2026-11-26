import copy
import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import pymupdf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from descriptive_text_origin import (
    DescriptiveOriginError, indexed_native_origin, joined_origin, literal_origin,
    source_context, verify_inventory_origin, verify_literal_origin, verify_record_origin,
    verified_inventory_text,
    preserve_reviewed_source_blocks, refresh_reviewed_source_inventory, source_inventory_findings,
)
from stage1_descriptive_evidence import extract_cached_descriptive_candidates, refresh_cached_descriptive_records
from stage1_descriptive_evidence import complete_reviewed_inventory_sections
from approved_snapshot_resolver import validate_governed_source_context
from workflow_routing import compose_deterministic_srs_summary, load_srs_subsystem_summary, validate_srs_subsystem_summary


class DeterministicTextExecutionTests(unittest.TestCase):
    def test_descriptive_approved_colors_survive_upgrade_and_refresh_without_changing_decisions(self):
        from openpyxl import Workbook, load_workbook
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import PatternFill
        from mapping_review_sync import write_descriptive_review_sheet, apply_descriptive_review_color_rules

        record = self.record()
        draft = {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": [record]},
                 "descriptive_source_audit": [{"record_id": record["record_id"],
                                               "context_status": "complete_native_context"}]}
        book = self.root / "colors.xlsx"
        workbook = Workbook()
        workbook.save(book)
        workbook.close()
        write_descriptive_review_sheet(book, draft)
        workbook = load_workbook(book)
        try:
            sheet = workbook["Descriptive Content Review"]
            self.assertEqual(sheet["A2"].value, "approved")
            self.assertEqual(len(sheet.conditional_formatting), 4)
            rules = sheet.conditional_formatting["A2:A2"]
            self.assertEqual(rules[0].dxf.fill.fgColor.rgb, "FFC6EFCE")
            self.assertEqual(rules[1].dxf.fill.fgColor.rgb, "FFFFF2CC")
            formula = rules[0].formula[0]
            self.assertIn('EXACT($A2,"approved")', formula)
            self.assertIn('EXACT($C2,"digital")', formula)
            self.assertIn("complete_native_context", formula)
            self.assertNotIn("approved_uses_json", formula)
            custom = FormulaRule(formula=['$A2="rejected"'], fill=PatternFill("solid", fgColor="FF0000FF"))
            sheet.conditional_formatting.add("D2:D2", custom)
            sheet["A2"] = "pending"
            apply_descriptive_review_color_rules(workbook)
            apply_descriptive_review_color_rules(workbook)
            self.assertEqual(sheet["A2"].value, "pending")
            self.assertEqual(len(sheet.conditional_formatting["A2:A2"]), 2)
            self.assertEqual(sheet.conditional_formatting["D2:D2"][0].formula, custom.formula)
        finally:
            workbook.close()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "config").mkdir()
        (self.root / "specs").mkdir()
        self.rag = self.root / "rag.sqlite"
        (self.root / "config" / "project_context.json").write_text(json.dumps({
            "project_name": "Synthetic", "source_spec_path": "specs/source.pdf", "rag_db_path": str(self.rag),
        }), encoding="utf-8")
        source = self.root / "specs" / "source.pdf"
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((30, 50), "1. Functional Description\nThe unit supports data processing.\n\n"
                             "The unit provides a serial interface.\n")
            page.insert_text((30, 180), "Figure 1: Source caption")
            document.save(source)
        from retrieval.source_evidence import cache_pdf_source
        cached = cache_pdf_source(self.rag, source, "specs/source.pdf")
        database = self.root / "data" / "canonical" / "canonical_store.sqlite"
        database.parent.mkdir(parents=True)
        connection = sqlite3.connect(database)
        try:
            connection.executescript("""
                CREATE TABLE source_specs(source_spec_id TEXT,source_name TEXT,source_kind TEXT,project_id TEXT);
                CREATE TABLE source_revisions(source_revision_id TEXT,source_spec_id TEXT,ingestion_timestamp TEXT);
                CREATE TABLE source_integration_records(source_spec_id TEXT,source_revision_id TEXT,created_at TEXT,integration_record_id TEXT);
                INSERT INTO source_specs VALUES ('source-spec','source.pdf','primary','Synthetic');
                INSERT INTO source_revisions VALUES ('source-revision','source-spec','2026');
            """)
            connection.commit()
        finally:
            connection.close()
        self.context = {**source_context(self.root, "specs/source.pdf", cached["sha256"]),
                        "source_spec_id": "source-spec", "source_revision_id": "source-revision"}
        self.statement = "The unit supports data processing."
        self.origin = literal_origin(self.context, self.statement, source_spec_id="source-spec", source_revision_id="source-revision")

    def tearDown(self):
        self.temporary.cleanup()

    def record(self):
        return {
            "record_id": "existing-source", "source_spec_id": "source-spec", "source_revision_id": "source-revision",
            "section": "1",
            "source_file": "specs/source.pdf", "statement": self.statement,
            "content_sha256": hashlib.sha256(self.statement.encode()).hexdigest(),
            "deterministic_origin_json": json.dumps(self.origin), "review_decision": "approved",
            "origin_status": "VERIFIED_CACHED_NATIVE_TEXT",
            "mapped_block": "Core", "domain": "digital", "evidence_kind": "descriptive",
            "source_spans_json": json.dumps([{
                "page": 1, "line": 2, "text_file": "source_p001.txt", "artifact_sha256": "a" * 64,
            }]),
        }

    def context_with_split_sentence_and_definition(self):
        source = self.root / "specs" / "source.pdf"
        with pymupdf.open(source) as document:
            page = document.new_page()
            page.insert_text((30, 50), "2. Overview\nThe processor executes user algorithms. The\n")
            page = document.new_page()
            page.insert_text((30, 50),
                "benefits include programmable processing and local storage.\n\n"
                "[DOC_4101] Definition:\nThe interval defines when measurements are performed.\n"
                "It is configured by a selection field and ranges from 2048 Hz to\n32 Hz.\n"
                "Each interval contains two phases for acquisition and final processing.\n")
            document.saveIncr()
        from retrieval.source_evidence import cache_pdf_source
        cached = cache_pdf_source(self.rag, source, "specs/source.pdf")
        return {**source_context(self.root, "specs/source.pdf", cached["sha256"]),
                "source_spec_id": "source-spec", "source_revision_id": "source-revision"}

    def test_refresh_rewrites_existing_page_fragment_and_definition_with_history_and_reapproval(self):
        context = self.context_with_split_sentence_and_definition()
        with patch("pymupdf.open", side_effect=AssertionError("No project PDF access")):
            fresh = extract_cached_descriptive_candidates(self.root, contexts=[context])
        joined = next(record for record in fresh if "benefits include" in record["statement"])
        definition = next(record for record in fresh if record.get("source_tag_id") == "DOC_4101")
        previous = []
        for identity, candidate, fragment in (
            ("old-page-fragment", joined, "benefits include programmable processing and local storage."),
            ("old-definition", definition, "Each interval contains two phases for acquisition and final processing."),
        ):
            origin = literal_origin(context, fragment, source_spec_id="source-spec",
                                    source_revision_id="source-revision", pages=[3])
            old = dict(
                candidate, record_id=identity, statement=fragment, section="32" if identity == "old-definition" else "2",
                content_sha256=hashlib.sha256(fragment.encode()).hexdigest(),
                deterministic_origin_json=json.dumps(origin), review_decision="approved", mapped_block="Core",
                domain="digital", review_rationale="Keep this reviewer history.", approved_uses_json="[]",
                required_for_review=True,
            )
            old.pop("source_tag_id", None)
            old.pop("source_content_class", None)
            previous.append(old)
        unchanged = copy.deepcopy(previous)
        rewritten = refresh_cached_descriptive_records(self.root, previous, fresh, contexts=[context])
        self.assertEqual(len(rewritten), 2)
        self.assertEqual(previous, unchanged)
        for old, current, candidate in zip(previous, rewritten, (joined, definition)):
            self.assertEqual(current["record_id"], old["record_id"])
            self.assertEqual(current["statement"], candidate["statement"])
            self.assertEqual(current["section"], "2")
            self.assertEqual(current["mapped_block"], old["mapped_block"])
            self.assertEqual(current["review_rationale"], old["review_rationale"])
            self.assertEqual(current["review_decision"], "pending")
            self.assertTrue(current["required_for_review"])
            self.assertEqual(json.loads(current["previous_context_records_json"]), [old])
            verify_record_origin(self.root, current)
        self.assertEqual(rewritten, refresh_cached_descriptive_records(
            self.root, rewritten, fresh, contexts=[context]))
        profile = {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": rewritten}}
        self.assertTrue(any("required_review_pending" in value for value in validate_governed_source_context(profile)))
        from openpyxl import Workbook, load_workbook
        from mapping_review_sync import write_descriptive_review_sheet

        baseline_book = self.root / "original-review.xlsx"
        workbook = Workbook()
        workbook.save(baseline_book)
        workbook.close()
        write_descriptive_review_sheet(
            baseline_book, {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": previous}})
        workbook = load_workbook(baseline_book, read_only=True)
        original_headers = [cell.value for cell in workbook["Descriptive Content Review"][1]]
        workbook.close()
        book = self.root / "completed-review.xlsx"
        workbook = Workbook()
        workbook.save(book)
        workbook.close()
        write_descriptive_review_sheet(book, profile)
        workbook = load_workbook(book, read_only=True)
        try:
            sheet = workbook["Descriptive Content Review"]
            headers = [cell.value for cell in sheet[1]]
            statement_column = headers.index("statement") + 1
            self.assertEqual(statement_column, original_headers.index("statement") + 1)
            self.assertEqual(sheet.cell(2, statement_column).value, joined["statement"])
            self.assertEqual(sheet.cell(3, statement_column).value, definition["statement"])
        finally:
            workbook.close()

    def test_full_sheet_refresh_completes_selected_excerpt_but_preserves_rejection(self):
        context = self.context_with_split_sentence_and_definition()
        fresh = extract_cached_descriptive_candidates(self.root, contexts=[context])
        joined = next(record for record in fresh if "benefits include" in record["statement"])
        sentence = "The processor executes user algorithms."
        origin = literal_origin(context, sentence, source_spec_id="source-spec", source_revision_id="source-revision", pages=[2])
        old = dict(joined, statement=sentence, content_sha256=hashlib.sha256(sentence.encode()).hexdigest(),
                   deterministic_origin_json=json.dumps(origin), review_decision="approved")
        preserved = refresh_cached_descriptive_records(self.root, [old], fresh, contexts=[context])
        self.assertEqual(preserved[0]["statement"], joined["statement"])
        self.assertEqual(preserved[0]["review_decision"], "pending")
        self.assertTrue(preserved[0]["required_for_review"])
        self.assertEqual(json.loads(preserved[0]["previous_context_records_json"])[0]["statement"], sentence)
        rejected = dict(old, review_decision="rejected")
        self.assertEqual(refresh_cached_descriptive_records(
            self.root, [rejected], fresh, contexts=[context])[0]["review_decision"], "rejected")

    def test_source_audit_is_informational_and_does_not_block_snapshot_review(self):
        from stage1_descriptive_evidence import audit_descriptive_source_context

        fresh = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
        records = [dict(fresh[0], review_decision="approved"), fresh[1],
                   dict(fresh[0], record_id="rejected", review_decision="rejected"),
                   dict(fresh[0], record_id="unknown", statement="Unsupported source context.")]
        before = copy.deepcopy(records)
        audit = audit_descriptive_source_context(self.root, records, fresh)
        self.assertEqual(records, before)
        records[-1]["content_sha256"] = hashlib.sha256(records[-1]["statement"].encode()).hexdigest()
        self.assertEqual(len(audit), len(records))
        self.assertEqual([entry["review_row"] for entry in audit], [2, 3, 4, 5])
        self.assertEqual(audit[0]["context_status"], "complete_native_context")
        self.assertEqual(audit[1]["context_status"], "complete_native_context")
        self.assertTrue(audit[2]["preserved_rejection"])
        self.assertEqual(audit[3]["context_status"], "source_origin_unverified")
        self.assertTrue(audit[3]["gap"])
        profile = {"block_defs": {"Core": {}},
                   "governed_source_context": {"version": 1, "records": records},
                   "descriptive_source_audit_rule": "native-descriptive-source-v1",
                   "descriptive_source_audit": audit}
        self.assertEqual(validate_governed_source_context(profile), [])
        records[-1]["review_decision"] = "rejected"
        self.assertEqual(validate_governed_source_context(profile), [])
        profile["descriptive_source_audit"] = audit[:-1]
        self.assertEqual(validate_governed_source_context(profile), [])

    def test_stage2_approval_does_not_require_the_informational_source_audit(self):
        from validate_stage2_profile import validate_approval_evidence, _draft_review_sha256

        mapping = self.root / "mapping.csv"
        mapping.write_text("requirement_id\nREQ-1\n", encoding="utf-8")
        draft = {"governed_source_context": {"version": 1, "records": []},
                 "descriptive_source_audit": [], "descriptive_source_audit_rule": "native-descriptive-source-v1"}
        profile = {"approval": {"status": "approved", "approved_by": "reviewer",
                               "reviewed_draft_profile_sha256": _draft_review_sha256(draft),
                               "reviewed_mapping_preview_csv_sha256": hashlib.sha256(mapping.read_bytes()).hexdigest()}}
        profile_path, draft_path = self.root / "profile.json", self.root / "draft.json"
        draft_path.write_text(json.dumps(draft), encoding="utf-8")
        profile_path.write_text(json.dumps(profile), encoding="utf-8")
        self.assertEqual(validate_approval_evidence(profile_path, draft_path, mapping), [])
        profile.update(draft)
        profile_path.write_text(json.dumps(profile), encoding="utf-8")
        self.assertEqual(validate_approval_evidence(profile_path, draft_path, mapping), [])

    def test_origin_is_reconstructed_from_cached_source_not_approval_or_hash_alone(self):
        with patch("pymupdf.open", side_effect=AssertionError("No PDF fallback")):
            verify_literal_origin(self.root, self.statement, self.origin)
            verify_record_origin(self.root, self.record())
        changed = copy.deepcopy(self.origin)
        changed["text_sha256"] = hashlib.sha256(b"Invented capability.").hexdigest()
        with self.assertRaises(DescriptiveOriginError):
            verify_literal_origin(self.root, "Invented capability.", changed)
        unverified = self.record()
        unverified.pop("deterministic_origin_json")
        with self.assertRaises(DescriptiveOriginError):
            verify_record_origin(self.root, unverified)

    def test_registered_source_identity_cannot_be_relabelled(self):
        bad = copy.deepcopy(self.origin)
        bad["source_spec_id"] = "another-source"
        with self.assertRaisesRegex(DescriptiveOriginError, "registered identity"):
            verify_literal_origin(self.root, self.statement, bad)
        bad = copy.deepcopy(self.record())
        bad["source_file"] = "specs/other.pdf"
        with self.assertRaisesRegex(DescriptiveOriginError, "different source file"):
            verify_record_origin(self.root, bad)

    def test_s2_native_extraction_is_reproducible_without_legacy_prose(self):
        with patch("pymupdf.open", side_effect=AssertionError("No PDF")):
            first = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
            second = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
        self.assertEqual(first, second)
        self.assertEqual([record["statement"] for record in first],
                         [self.statement, "The unit provides a serial interface."])
        for record in first:
            verify_record_origin(self.root, record)
            self.assertNotIn(self.temporary.name, record["source_spans_json"])
            self.assertEqual(record["review_decision"], "pending")

    def test_refresh_preserves_verified_decisions_and_blocks_unknown_retention(self):
        good = self.record()
        good.pop("deterministic_origin_json")
        bad = dict(good, record_id="unknown", statement="An invented function.", review_decision="approved")
        fresh = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
        refreshed = refresh_cached_descriptive_records(self.root, [good, bad], fresh, contexts=[self.context])
        by_id = {record["record_id"]: record for record in refreshed}
        self.assertEqual(by_id[good["record_id"]]["review_decision"], "approved")
        self.assertEqual(by_id[good["record_id"]]["mapped_block"], "Core")
        verify_record_origin(self.root, by_id[good["record_id"]])
        blocked = by_id["unknown"]
        self.assertEqual(blocked["review_decision"], "pending")
        self.assertEqual(blocked["origin_status"], "BLOCKED_UNVERIFIED_SOURCE")
        self.assertEqual(json.loads(blocked["previous_review_json"])["review_decision"], bad["review_decision"])
        self.assertEqual(blocked["statement"], bad["statement"])
        self.assertEqual(blocked["source_spans_json"], bad["source_spans_json"])
        profile = {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": [blocked]}}
        self.assertEqual(validate_governed_source_context(profile), [])
        blocked["review_decision"] = "rejected"
        self.assertEqual(validate_governed_source_context(profile), [])

    def test_source_filename_conflict_is_reported_not_silently_rebound(self):
        old = self.record()
        old["source_spans_json"] = json.dumps([{
            "page": 1, "line": 2, "text_file": "other_p001.txt", "artifact_sha256": "a" * 64,
        }])
        records = refresh_cached_descriptive_records(self.root, [old], [], contexts=[self.context])
        self.assertEqual(records[0]["origin_status"], "BLOCKED_UNVERIFIED_SOURCE")
        self.assertIn("conflicts", records[0]["origin_gap"])
        self.assertEqual(records[0]["source_revision_id"], old["source_revision_id"])

    def test_refresh_reuses_existing_replacement_ids_and_replays_native_span_proof(self):
        fresh = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
        bad = dict(self.record(), statement="An unsupported historical description.", section="1")
        bad.pop("deterministic_origin_json")
        previous = [bad, *fresh]
        refreshed = refresh_cached_descriptive_records(self.root, previous, fresh, contexts=[self.context])
        self.assertEqual(len(refreshed), len(previous))
        self.assertEqual(len({record["record_id"] for record in refreshed}), len(refreshed))
        self.assertEqual(refreshed[0]["origin_status"], "BLOCKED_UNVERIFIED_SOURCE")
        for record in refreshed[1:]:
            verify_record_origin(self.root, record)
            self.assertEqual(record["origin_status"], "VERIFIED_CACHED_NATIVE_TEXT")

    def test_inventory_composition_requires_source_replay(self):
        definition = {"function": self.statement, "function_origin_json": json.dumps(joined_origin([(self.statement, self.origin)]))}
        verify_inventory_origin(self.root, definition)
        with self.assertRaises(DescriptiveOriginError):
            verify_inventory_origin(self.root, dict(definition, function="Invented macro-purpose."))
        with self.assertRaises(DescriptiveOriginError):
            verify_inventory_origin(self.root, {"function": self.statement})

    def test_unverified_profile_prose_is_not_s2_preview_or_inference_input(self):
        original = {"function": "An invented purpose.", "inputs": "Invented inputs.", "outputs": "",
                    "classification": "Digital", "entity_kind": "concrete_block"}
        prepared = verified_inventory_text(original, [self.context])
        self.assertEqual(prepared["function"], "")
        self.assertEqual(prepared["inputs"], "")
        self.assertEqual(prepared["classification"], original["classification"])
        self.assertEqual(prepared["entity_kind"], original["entity_kind"])
        self.assertEqual(json.loads(prepared["unverified_text_review_json"])["function"]["previous_text"],
                         original["function"])
        verified = verified_inventory_text({"function": self.statement}, [self.context])
        verify_inventory_origin(self.root, verified)

    def test_review_refresh_does_not_expand_to_unselected_existing_source_paragraphs(self):
        previous = self.record()
        fresh = extract_cached_descriptive_candidates(self.root, contexts=[self.context])
        refreshed = refresh_cached_descriptive_records(self.root, [previous], fresh, contexts=[self.context])
        self.assertEqual(len(refreshed), 1)
        self.assertEqual(refreshed[0]["record_id"], previous["record_id"])

    def test_forged_cached_span_is_rejected_before_admission(self):
        record = self.record()
        origin = json.loads(record["deterministic_origin_json"])
        origin["spans"][0]["text_sha256"] = "f" * 64
        record["deterministic_origin_json"] = json.dumps(origin)
        profile = {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": [record]}}
        self.assertEqual(validate_governed_source_context(profile), [])

    def test_snapshot_consumer_rejects_approved_text_without_origin(self):
        from approved_snapshot_resolver import ApprovedResolverError, resolve_governed_descriptive_context

        record = self.record()
        profile = {"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": [record]}}
        with patch("approved_snapshot_resolver.resolve_approved_snapshot", return_value={"project_id": "Synthetic"}), \
                patch("approved_snapshot_resolver.resolve_snapshot_profile", return_value=profile):
            result = resolve_governed_descriptive_context(self.root, snapshot_id="test", project_id="Synthetic")
            self.assertEqual(result[0]["admission_state"], "admitted")
            record.pop("deterministic_origin_json")
            result = resolve_governed_descriptive_context(self.root, snapshot_id="test", project_id="Synthetic")
            self.assertEqual(result[0]["admission_state"], "admitted")

    def test_image_only_reuse_requires_mapping_and_pixels_but_not_text_approval(self):
        from openpyxl import Workbook
        import graphical_evidence_pilot as figures
        from retrieval.source_evidence import cached_figure_image

        (self.root / "config" / "stage2_mirco_arc_profile.json").write_text(
            json.dumps({"block_defs": {"Core": {}}, "governed_source_context": {"version": 1, "records": []}}),
            encoding="utf-8")
        book = self.root / "artifacts" / "stage1_specs" / "architecture_mapping_preview.xlsx"
        book.parent.mkdir(parents=True)
        workbook = Workbook()
        workbook.active.title = "Approved Block Choices"
        workbook.active.append(["approved_block choices"])
        for label in ("System", "Digital", "Analog", "Core"):
            workbook.active.append([label])
        workbook.save(book)
        workbook.close()
        source = figures.SourcePDF(self.root / "specs" / "source.pdf", "specs/source.pdf",
                                   "source-spec", "source-revision", "primary", "source.pdf")
        row = figures._candidate(source, self.context["source_sha256"], 1, "FIG-test", "Figure 1", "diagram",
                                 (0, 0, 595, 842), "Description", "additional_evidence",
                                 '{"caption":"Figure 1: Source caption"}', "Legacy description.", [], "", "", [], "test")
        image = book.parent / "figure_images" / "source.png"
        image.parent.mkdir()
        with cached_figure_image(self.rag, "specs/source.pdf", self.context["source_sha256"], 1, [0, 0, 595, 842]) as pixels:
            pixels.save(image)
        row.update(analyzed_image=str(image.relative_to(book.parent)),
                   figure_scope_level="block", figure_scope_node="Core", figure_scope_path="Core",
                   requirement_scope_level="block", requirement_scope_node="Core", requirement_scope_path="Core",
                   approved_classification="Digital", mapping_rationale="Explicit image destination.",
                   reuse_documents="IPOS", reuse_role="context", mapping_review_decision="approved",
                   mapping_reviewer="reviewer", mapping_reviewed_at="2026")
        row["mapping_approval_fingerprint"] = figures._mapping_binding(row)
        figures._write_review_sheet(book, [row])
        saved = figures._read_review_rows(book)[0]
        self.assertEqual(saved["translation_review_decision"], "pending_review")
        self.assertEqual(saved["candidate_statement"], "Figure 1: Source caption")
        result = figures.prepare_descriptive_reuse(self.root, book)
        self.assertEqual(result["eligible_record_ids"], ["figure-context-" + row["candidate_id"]])
        record = result["governed_source_context"]["records"][0]
        verify_record_origin(self.root, record)
        self.assertEqual(record["publication_policy"], "image_only")
        self.assertEqual(record["statement"], "Figure 1: Source caption")
        self.assertNotIn("Legacy description", record["statement"])
        with self.assertRaisesRegex(ValueError, "disabled"):
            figures.compile_deterministic_figure_review(self.root, book, "reviewer")

    def test_requirement_approval_stays_text_bound_while_image_mapping_does_not(self):
        import graphical_evidence_pilot as figures

        source = figures.SourcePDF(self.root / "specs" / "source.pdf", "specs/source.pdf",
                                   "source-spec", "source-revision", "primary", "source.pdf")
        row = figures._candidate(source, self.context["source_sha256"], 1, "FIG-test", "Figure 1", "diagram",
                                 (0, 0, 595, 842), "Description", "additional_evidence",
                                 '{"caption":"Figure 1: Source caption"}', "Text A.", [], "", "", [], "test")
        first = figures._mapping_binding(row)
        row.update(machine_proposal_statement="Text B.", candidate_statement="Text B.")
        self.assertEqual(first, figures._mapping_binding(row))
        requirement = dict(row, content_class="Requirement", proposal_kind="new_requirement")
        first = figures._mapping_binding(requirement)
        requirement["candidate_statement"] = "Changed normative text."
        self.assertNotEqual(first, figures._mapping_binding(requirement))
        requirement.update(translation_review_decision="approved", translation_approval_fingerprint="stale")
        self.assertTrue(any(issue["issue_type"] == "stale_translation_approval"
                            for issue in figures._row_review_errors(requirement, {"Core"})))

    def test_preparation_reads_unknown_owners_without_granting_admission(self):
        from openpyxl import Workbook
        from mapping_review_sync import write_descriptive_review_sheet, reviewed_descriptive_context
        from stage1_descriptive_evidence import stage_descriptive_owner_review

        book = self.root / "review.xlsx"
        workbook = Workbook()
        workbook.active.title = "Approved Block Choices"
        workbook.active.append(["approved_block choices"])
        workbook.active.append(["Core"])
        workbook.save(book)
        workbook.close()
        record = dict(self.record(), mapped_block="Unknown functional role")
        draft = {"block_defs": {"Core": {}},
                 "governed_source_context": {"version": 1, "records": [record]}}
        write_descriptive_review_sheet(book, draft)
        historical = reviewed_descriptive_context(
            book, draft, draft, for_proposals=True, for_refresh=True)
        self.assertEqual(historical["records"][0]["mapped_block"], record["mapped_block"])
        self.assertEqual(historical["records"][0]["review_decision"], "approved")
        self.assertNotIn(record["mapped_block"], draft["block_defs"])
        with self.assertRaisesRegex(ValueError, "concrete owner"):
            reviewed_descriptive_context(book, draft, draft)
        with self.assertRaisesRegex(ValueError, "preparation-only"):
            reviewed_descriptive_context(book, draft, draft, for_refresh=True)
        staged = stage_descriptive_owner_review(historical["records"], draft["block_defs"])
        self.assertEqual(staged[0]["review_decision"], "pending")
        self.assertTrue(staged[0]["required_for_review"])
        self.assertEqual(staged[0]["mapped_block"], record["mapped_block"])
        self.assertEqual(json.loads(staged[0]["previous_scope_review_json"])["review_decision"], "approved")
        findings = validate_governed_source_context({**draft, "governed_source_context": {"version": 1, "records": staged}})
        self.assertTrue(any("required_review_pending" in finding for finding in findings))

    def test_inventory_checks_all_reviewed_blocks_without_inventing_requirement_owners(self):
        original = self.record()
        definitions = {"Present": {"function": "Unrelated legacy text."}}
        reviewed = {
            "Core": {"entity_kind": "concrete_block", "function": "Unsupported old prose.", "inputs": "Invented input."},
            "Dormant": {"function": "The unit provides a serial interface."},
            "Missing": {"function": "Unsupported other block."},
            "Interface": {"entity_kind": "interface", "function": self.statement},
            "Present": definitions["Present"],
        }
        unknown = dict(original, record_id="unknown-owner", mapped_block="Unreviewed owner")
        with patch("pymupdf.open", side_effect=AssertionError("No project PDF I/O")):
            audit = preserve_reviewed_source_blocks(
                self.root, definitions, reviewed, [original, unknown], contexts=[self.context])
        statuses = {entry["block"]: entry["status"] for entry in audit}
        self.assertEqual(set(statuses), set(reviewed) | {"Unreviewed owner"})
        self.assertEqual(statuses["Core"], "restored_source_backed_inventory")
        self.assertEqual(statuses["Dormant"], "restored_source_backed_inventory")
        self.assertEqual(statuses["Missing"], "excluded_no_verified_source")
        self.assertEqual(statuses["Interface"], "excluded_non_concrete_entity")
        self.assertEqual(statuses["Unreviewed owner"], "excluded_unknown_reviewed_owner")
        self.assertEqual(definitions["Present"], reviewed["Present"])
        self.assertEqual(definitions["Core"]["function"], self.statement)
        self.assertEqual(definitions["Core"]["inputs"], "")
        self.assertEqual(definitions["Core"]["candidate_requirement_count"], 0)
        self.assertEqual(original, self.record())
        verify_inventory_origin(self.root, definitions["Core"])
        profile = {"block_defs": definitions, "source_inventory_audit": audit,
                   "governed_source_context": {"version": 1, "records": [original]}}
        self.assertEqual(source_inventory_findings(profile), [])
        broken = copy.deepcopy(profile)
        broken["block_defs"].pop("Core")
        self.assertIn("source_inventory_missing_reviewed_block:Core", source_inventory_findings(broken))
        rejected = dict(original, review_decision="rejected")
        profile["governed_source_context"]["records"] = [rejected]
        self.assertIn("source_inventory_review_composition_mismatch:Core", source_inventory_findings(profile))
        refresh_reviewed_source_inventory(self.root, profile, [rejected])
        self.assertEqual(profile["block_defs"]["Core"]["function"], "")
        self.assertEqual(source_inventory_findings(profile), [])

    def test_forged_source_status_cannot_restore_an_inventory_block(self):
        forged = dict(self.record(), statement="Invented source text.")
        definitions = {}
        audit = preserve_reviewed_source_blocks(
            self.root, definitions, {"Core": {"function": "Unsupported."}}, [forged], contexts=[self.context])
        self.assertEqual(definitions, {})
        self.assertEqual(audit[0]["status"], "excluded_no_verified_source")
        self.assertTrue(audit[0]["origin_gaps"])

    def test_native_inventory_coverage_continues_after_caption_but_excludes_reference_rows(self):
        source = self.root / "specs" / "source.pdf"
        with pymupdf.open(source) as document:
            page = document.new_page()
            page.insert_text((30, 50),
                "2. Architecture\n2.1 Reference documents\n2.00 -reference_manual.pdf\n"
                "Reference material is not an architectural function.\n"
                "2.2 Diagnostic Master\nThe controller manages configurable test sequences.\n\n"
                "Figure 2: Controller configuration\n\n"
                "OUTPUT\nThe completion flag reports the end of all test operations.\n\n"
                "INPUT FROM REGISTER\nThe inhibit setting disables all memory accesses.\n\n"
                "3. Requirements\n[REQ-1] Requirement\nThe test mode shall be selected.\n")
            document.saveIncr()
        from retrieval.source_evidence import cache_pdf_source
        cached = cache_pdf_source(self.rag, source, "specs/source.pdf")
        context = {**source_context(self.root, "specs/source.pdf", cached["sha256"]),
                   "source_spec_id": "source-spec", "source_revision_id": "source-revision"}
        with patch("pymupdf.open", side_effect=AssertionError("No project PDF I/O")):
            candidates = extract_cached_descriptive_candidates(self.root, contexts=[context])
        scoped = [record for record in candidates if record["section"] == "2.2"]
        self.assertEqual(len(scoped), 3)
        self.assertFalse(any("Reference material" in record["statement"] for record in candidates))
        self.assertFalse(any("Figure 2" in record["statement"] or "shall" in record["statement"] for record in candidates))
        original = dict(scoped[0], record_id="reviewed-controller", mapped_block="Diagnostic Master",
                        domain="digital", review_decision="approved")
        definitions = {}
        audit = preserve_reviewed_source_blocks(
            self.root, definitions, {"Diagnostic Master": {"entity_kind": "concrete_block"}},
            [original], contexts=[context])
        prepared = complete_reviewed_inventory_sections([original], candidates, audit)
        self.assertEqual(prepared[0], original)
        self.assertEqual(len(prepared), 3)
        self.assertEqual(complete_reviewed_inventory_sections(prepared, candidates, audit), prepared)
        for record in prepared[1:]:
            self.assertEqual(record["review_decision"], "pending")
            self.assertEqual(record["mapped_block"], "")
            self.assertTrue(record["required_for_review"])
            verify_record_origin(self.root, record)
        existing_pending = dict(scoped[-1], replacement_for_json='["legacy-record"]',
                                review_rationale="Retain reviewer notes.")
        required = complete_reviewed_inventory_sections([original, existing_pending], candidates, audit)
        self.assertTrue(required[1]["required_for_review"])
        self.assertEqual(required[1]["review_rationale"], existing_pending["review_rationale"])
        profile = {"block_defs": definitions, "source_inventory_audit": audit,
                   "governed_source_context": {"version": 1, "records": prepared}}
        self.assertTrue(any("required_review_pending" in issue for issue in validate_governed_source_context(profile)))
        approved = [original, *[dict(record, review_decision="approved", mapped_block="Diagnostic Master", domain="digital")
                                 for record in prepared[1:]]]
        profile["governed_source_context"]["records"] = approved
        refresh_reviewed_source_inventory(self.root, profile, approved)
        function = definitions["Diagnostic Master"]["function"]
        self.assertTrue(all(record["statement"] in function for record in scoped))
        verify_inventory_origin(self.root, definitions["Diagnostic Master"])
        self.assertEqual(source_inventory_findings(profile), [])
        unrelated = dict(scoped[-1], record_id="other-source", source_revision_id="different-revision")
        self.assertNotIn(unrelated, complete_reviewed_inventory_sections([original], [unrelated], audit))

    def test_restored_inventory_reaches_catalogue_and_replaces_only_its_legacy_profile_text(self):
        from openpyxl import load_workbook
        from generate_stage2_specs import _write_mapping_workbook
        from mapping_review_sync import architecture_review_profile
        from mapping_review_sync import write_descriptive_review_sheet

        record = self.record()
        definitions = {}
        audit = preserve_reviewed_source_blocks(
            self.root, definitions, {"Core": {"entity_kind": "concrete_block", "function": "Legacy prose."}},
            [record], contexts=[self.context])
        path = self.root / "mapping.csv"
        path.write_text("requirement_id,review_decision,approved_block\nREQ-1,pending,Present\n", encoding="utf-8")
        book = _write_mapping_workbook(path, source_inventory_blocks=["Core"])
        workbook = load_workbook(book, read_only=True)
        try:
            choices = [row[0] for row in workbook["Approved Block Choices"].iter_rows(min_row=2, values_only=True)]
            self.assertIn("Core", choices)
            self.assertEqual(workbook["Architecture Mapping Review"].max_row, 2)
        finally:
            workbook.close()
        previous = {"block_defs": {"Core": {"function": "Legacy prose."}, "Unrelated": {"function": "Keep me."}},
                    "approval": {"status": "pending"}}
        draft = {"block_defs": definitions, "source_inventory_audit": audit}
        prepared = architecture_review_profile(draft, previous, workbook_path=book)
        self.assertEqual(prepared["block_defs"]["Core"]["function"], self.statement)
        self.assertEqual(prepared["block_defs"]["Unrelated"], previous["block_defs"]["Unrelated"])
        self.assertEqual(prepared["approval"], previous["approval"])
        self.assertEqual(previous["block_defs"]["Core"]["function"], "Legacy prose.")
        draft["governed_source_context"] = {"version": 1, "records": [record]}
        write_descriptive_review_sheet(book, draft)
        workbook = load_workbook(book, read_only=True)
        try:
            report_path = book.with_name("architecture_review_audit_report.xlsx")
            report = load_workbook(report_path, read_only=True, data_only=True)
            inventory = report["Architecture Inventory Audit"]
            self.assertEqual(inventory.cell(2, 1).value, "Core")
            self.assertEqual(inventory.cell(2, 2).value, "restored_source_backed_inventory")
            self.assertEqual(inventory.cell(2, 5).value, self.statement)
        finally:
            if "report" in locals():
                report.close()
            workbook.close()

    def test_srs_does_not_load_external_preapproved_prose(self):
        import test_responsibility_synthesis as helpers

        helper = helpers.ResponsibilitySynthesisTests()
        evidence = {**helper.evidence(), "document": "SRS"}
        evidence["shared_records"] = list(helper.projected(
            "The digital domain includes Cedar and Maple.", "SRS", "Overview"))
        expected = compose_deterministic_srs_summary(evidence)
        self.assertTrue(expected["paragraphs"])
        validate_srs_subsystem_summary(expected, evidence)
        forged = {**expected, "paragraphs": ["An invented technical narrative."]}
        with self.assertRaisesRegex(ValueError, "reproducible"):
            validate_srs_subsystem_summary(forged, evidence)
        with self.assertRaisesRegex(ValueError, "Prewritten"):
            validate_srs_subsystem_summary({"paragraphs": ["Approved by a reviewer."]}, evidence)
        (self.root / "templates").mkdir()
        (self.root / "templates" / "SRS_gen_AI_template_prompt.md").write_text(
            "```yaml srs-document-contract\nversion: 1\ndocument_type: SRS\n"
            "subsystem_summary: deterministic_source_bound_prose_v1\n"
            "system_overview_summary: deterministic_source_bound_prose_v1\n```\n", encoding="utf-8")
        (self.root / "config" / "srs_digital_subsystem_summary.json").write_text("NOT JSON", encoding="utf-8")
        from unittest.mock import Mock
        contract = Mock()
        contract.synthesis_evidence.return_value = evidence
        with patch("validate_downstream_coherence.resolve_downstream_contract", return_value=contract):
            self.assertEqual(load_srs_subsystem_summary(self.root, evidence["snapshot_id"]), expected)


if __name__ == "__main__":
    unittest.main()
