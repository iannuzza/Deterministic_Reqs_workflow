import copy
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from openpyxl import Workbook, load_workbook
import pymupdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import graphical_evidence_pilot as pilot


class FigureDraftCompileTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        (self.root / "config").mkdir()
        (self.root / "config" / "project_context.json").write_text(
            '{"project_name":"Example"}', encoding="utf-8",
        )
        self.database = self.root / "data" / "canonical" / "canonical_store.sqlite"
        self.database.parent.mkdir(parents=True)
        connection = sqlite3.connect(self.database)
        connection.executescript("""
            CREATE TABLE canonical_requirements(
                canonical_requirement_id TEXT, project_id TEXT, source_req_id TEXT,
                current_revision_id TEXT, lifecycle_state TEXT);
            CREATE TABLE canonical_requirement_revisions(revision_id TEXT, approved_classification TEXT);
            CREATE TABLE requirement_provenance(
                revision_id TEXT, source_spec_id TEXT, source_revision_id TEXT, source_req_id TEXT);
            CREATE TABLE architecture_mappings(
                mapping_id TEXT, project_id TEXT, canonical_requirement_id TEXT,
                approved_block TEXT, lifecycle_state TEXT);
            INSERT INTO canonical_requirements VALUES ('can-one','Example','REQ_001','rev-one','approved');
            INSERT INTO canonical_requirement_revisions VALUES ('rev-one','Digital');
            INSERT INTO requirement_provenance VALUES ('rev-one','source','revision','REQ_001');
            INSERT INTO architecture_mappings VALUES ('map-one','Example','can-one','Unit One','approved');
        """)
        connection.commit()
        connection.close()
        self.book = self.root / "artifacts" / "validation" / "pilot" / "review.xlsx"
        self.book.parent.mkdir(parents=True)
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Approved Block Choices"
        sheet.append(["approved_block choices"])
        for node in ("System", "Digital", "Analog", "Unit One", "Unit Two"):
            sheet.append([node])
        workbook.create_sheet("Existing Review").append(["Preserve existing decisions"])
        workbook.save(self.book)
        workbook.close()
        self.source = pilot.SourcePDF(
            self.root / "source.pdf", "source.pdf", "source", "revision", "primary", "source.pdf",
        )

    def tearDown(self):
        self.temporary.cleanup()

    def candidate(self, key, *, content_class="Description", source_ids="REQ_001"):
        row = pilot._candidate(
            self.source, "a" * 64, 1, "FIG-" + key * 20, "Figure 1",
            "block_diagram", (1, 2, 30, 40), content_class,
            "new_requirement" if content_class == "Requirement" else "unresolved_correspondence",
            '{"caption":"Figure 1: Example diagram"}',
            "A source-supported proposal.", [], "native_text", "", [], key,
        )
        row["related_req_ids"] = source_ids
        return row

    def cached_description_candidates(self):
        from retrieval.source_evidence import cache_pdf_source
        from retrieval.source_context import retrieve_page_evidence

        (self.root / "config" / "domain_vocabulary.json").write_text("{}", encoding="utf-8")
        with pymupdf.open() as document:
            for heading, caption, lines in (
                ("5.1. Unit One", "Figure 1: Power sequence", [
                    "[REQ_0100] Requirement:",
                    "When i_reset rises, after at least 10 cycles of i_slow_clock,",
                    "o_enable shall be high and divided_clock is considered stable. [END]",
                    "[REQ_0101] Requirement:",
                    "When i_mask and o_enable are set to 1, o_fast_pd shall be low",
                    "after at least 40 cycles of divided_clock. [END]",
                ]),
                ("5.2. Unit Two", "Figure 2: Link entry", [
                    "[REQ_0200] Requirement:",
                    "When i_start is high, after at least 20 cycles of i_fast_clock,",
                    "o_ready shall be high. [END]",
                ]),
            ):
                page = document.new_page()
                page.insert_text((40, 60), heading)
                page.insert_text((40, 95), caption)
                page.insert_text((40, 130), "\n".join(lines), fontsize=9)
            document.save(self.source.path)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", self.source.path, self.source.relative_path,
        )
        rows = []
        for key, title, page in (("1", "Power sequence", 1), ("2", "Link entry", 2)):
            row = self.candidate(key, source_ids="")
            statement = f'The source presents "{title}" as a diagram diagram.'
            row.update(
                source_sha256=cached["sha256"], page=str(page), figure_type="diagram",
                figure_label=f"Figure {page}", review_caption=f"Figure {page}: {title}",
                evidence_text=json.dumps({"caption": f"Figure {page}: {title}"}),
                machine_proposal_statement=statement, candidate_statement=statement,
            )
            row["evidence_sha256"] = pilot._sha256_bytes(row["evidence_text"].encode())
            rows.append(row)
        for row in rows:
            cached_page = retrieve_page_evidence(
                self.root / "artifacts" / "rag" / "rag_index.sqlite", row["source_file"],
                row["source_sha256"], int(row["page"]),
            )
            image = self.book.parent / "figure_images" / ("image-" + row["figure_id"] + ".png")
            image.parent.mkdir(exist_ok=True)
            image.write_bytes(cached_page["page_png"])
            row["analyzed_image"] = str(image.relative_to(self.book.parent))
            row["region_bbox_pdf_points"] = "[0,0,595,842]"
        self.write_bound_proposals(rows)
        return rows

    def write_bound_proposals(self, rows):
        figures = {}
        for row in rows:
            first = row["source_file"] == "source.pdf" and row["page"] == "1"
            obj = (
                "the i_reset rising condition, at least 10 cycles of i_slow_clock before o_enable; "
                "i_mask and o_enable are set to 1 before the at least 40 cycles of divided_clock interval"
                if first else
                "i_start and o_ready separated by at least 20 cycles of i_fast_clock"
            )
            if row["source_file"] == "secondary.pdf":
                obj = "i_secondary high with o_secondary low"
            figures[row["figure_id"]] = {
                "identity": {key: row[key] for key in (
                    "figure_id", "source_file", "source_sha256", "source_revision_id", "page",
                )},
                "image_sha256": pilot._sha256_file(self.book.parent / row["analyzed_image"]),
                "panel_region": [0, 0, 1, 1], "figure_type": "timing",
                "observations": [{
                    "observation_id": "labelled-relationship", "basis": "depicted_in_bound_panel",
                    "subject": "The power sequence" if first else "The link-entry diagram",
                    "action": "show", "objects": [obj],
                    "note": "The labelled relationship is visible in this synthetic cached source panel.",
                }],
                "limitations": ["Pending review, not approval."],
            }
        self.book.with_name("figure_bound_interpretations.json").write_text(json.dumps({
            "schema_version": 1, "rule_id": pilot.FIGURE_DESCRIPTION_RULE, "figures": figures,
        }), encoding="utf-8")

    def test_contextual_fallback_fills_all_figures_and_preserves_timing_guards(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        with patch("pymupdf.open", side_effect=AssertionError("RAG only; no PDF/OCR fallback")):
            result = pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)
        for row in saved:
            evidence = json.loads(row["evidence_text"])
            lookup = evidence["rag_description_lookup"]
            self.assertEqual(lookup["route"], "contextual_semantic")
            self.assertEqual([attempt["stage"] for attempt in lookup["attempts"]],
                             ["exact_lexical", "normalized_lexical", "contextual_semantic"])
            self.assertFalse(row["candidate_statement"].startswith("The source presents"))
            self.assertEqual(row["translation_review_decision"], "pending_review")
            self.assertEqual(row["mapping_review_decision"], "pending_review")
            self.assertTrue(row["source_context"])
        first, second = saved
        self.assertIn("at least 10 cycles of i_slow_clock", first["candidate_statement"])
        self.assertIn("i_mask and o_enable are set to 1", first["candidate_statement"])
        self.assertIn("at least 40 cycles of divided_clock", first["candidate_statement"])
        self.assertNotIn("o_ready", first["candidate_statement"])
        self.assertIn("at least 20 cycles of i_fast_clock", second["candidate_statement"])
        self.assertNotIn("o_enable", second["candidate_statement"])
        self.assertEqual(result["interpretation_crosscheck"]["status"], "PASS")
        self.assertEqual(result["interpretation_crosscheck"]["RAG_descriptions_checked"], 2)
        self.assertEqual(result["interpretation_crosscheck"]["interpretation_gap_count"], 2)

    def test_gap_is_visible_even_when_mapping_inputs_are_complete(self):
        row = dict(self.candidate("1"), requirement_scope_node="Unit One", figure_scope_node="Unit One",
                   approved_classification="Digital", mapping_rationale="Human mapping.")
        pilot._write_review_sheet(self.book, [row])
        self.assertEqual(pilot._row_review_errors(row, {"Unit One"}), [])
        result = pilot.crosscheck_figure_review(self.root, self.book)
        self.assertEqual(result["status"], "PASS")
        self.assertEqual(result["interpretation_gap_count"], 1)
        workbook = load_workbook(self.book)
        self.assertNotIn(pilot.FIGURE_GAPS, workbook.sheetnames)
        workbook.close()
        from review_audit_report import report_path_for

        report_path = report_path_for(self.book)
        report = load_workbook(report_path, read_only=True, data_only=True)
        try:
            self.assertIn(pilot.FIGURE_GAPS, report.sheetnames)
            self.assertEqual(report[pilot.FIGURE_GAPS].cell(2, 5).value, "NOT_CHECKED")
            self.assertIn("full contextual description", report[pilot.FIGURE_GAPS].cell(2, 8).value)
        finally:
            report.close()
        report_path.unlink()
        self.assertEqual(pilot.crosscheck_figure_review(self.root, self.book)["status"], "PASS")

    def test_contextual_refill_preserves_human_and_reviewed_text(self):
        rows = self.cached_description_candidates()
        rows[0]["candidate_statement"] = "Human text, intentionally retained."
        rows[1].update(translation_review_decision="approved", translation_reviewer="Human reviewer")
        pilot._write_review_sheet(self.book, rows)
        before = pilot._read_review_rows(self.book)
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        after = pilot._read_review_rows(self.book)
        for original, saved in zip(before, after):
            for field in ("candidate_statement", "machine_proposal_statement", "evidence_text",
                          "translation_review_decision", "translation_approval_fingerprint"):
                self.assertEqual(saved[field], original[field])

    def test_crosscheck_rejects_changed_semantic_prose_or_source_revision(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        column = pilot.REVIEW_FIELDS.index("machine_proposal_statement") + 1
        sheet.cell(2, column, str(sheet.cell(2, column).value).replace("at least 10", "at least 1"))
        workbook.save(self.book)
        workbook.close()
        result = pilot.crosscheck_figure_review(self.root, self.book)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("belonging mismatch" in error for error in result["errors"]))

    def test_normalized_query_handles_punctuation_without_special_figure_rules(self):
        from retrieval.source_evidence import cache_pdf_source

        (self.root / "config" / "domain_vocabulary.json").write_text("{}", encoding="utf-8")
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "5.1. Unit One")
            page.insert_text((40, 95), "Figure 1: Start-up flow")
            page.insert_text((40, 130), "[REQ_0100] Description:")
            page.insert_text((40, 155), "The unit controls the start up flow. [END]")
            document.save(self.source.path)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", self.source.path, self.source.relative_path,
        )
        row = self.candidate("1", source_ids="")
        row.update(source_sha256=cached["sha256"],
                   evidence_text='{"caption":"Figure 1: Start-up flow"}',
                   candidate_statement='The source presents "Start-up flow" as a diagram diagram.',
                   machine_proposal_statement='The source presents "Start-up flow" as a diagram diagram.')
        from retrieval.source_context import retrieve_page_evidence
        image = self.book.parent / "figure_images" / "normalized.png"
        image.parent.mkdir(exist_ok=True)
        image.write_bytes(retrieve_page_evidence(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", row["source_file"],
            row["source_sha256"], 1,
        )["page_png"])
        row.update(analyzed_image=str(image.relative_to(self.book.parent)), region_bbox_pdf_points="[0,0,595,842]")
        self.write_bound_proposals([row])
        proposal_path = self.book.with_name("figure_bound_interpretations.json")
        payload = json.loads(proposal_path.read_text())
        payload["figures"][row["figure_id"]]["observations"][0].update(
            subject="The unit", action="control", objects=["the start up flow"],
        )
        proposal_path.write_text(json.dumps(payload), encoding="utf-8")
        pilot._write_review_sheet(self.book, [row])
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(json.loads(saved["evidence_text"])["rag_description_lookup"]["route"], "normalized_lexical")
        self.assertEqual(saved["candidate_statement"], "The unit controls the start up flow.")

    def test_secondary_source_context_never_reuses_primary_signals(self):
        from retrieval.source_evidence import cache_pdf_source

        rows = self.cached_description_candidates()
        secondary = self.root / "secondary.pdf"
        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "5.1. Unit Two")
            page.insert_text((40, 95), "Figure 1: Power sequence")
            page.insert_text((40, 130), "[REQ_0100] Requirement:")
            page.insert_text((40, 155), "When i_secondary is high, o_secondary shall be low. [END]")
            document.save(secondary)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", secondary, "secondary.pdf",
        )
        row = dict(rows[0], candidate_id="FIGCAND-secondary", figure_id="FIG-secondary",
                   source_file="secondary.pdf", source_kind="supplementary", source_spec_id="source-two",
                   source_revision_id="revision-two", source_sha256=cached["sha256"])
        from retrieval.source_context import retrieve_page_evidence
        image = self.book.parent / "figure_images" / "secondary.png"
        image.write_bytes(retrieve_page_evidence(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", "secondary.pdf", cached["sha256"], 1,
        )["page_png"])
        row["analyzed_image"] = str(image.relative_to(self.book.parent))
        self.write_bound_proposals([rows[0], row])
        pilot._write_review_sheet(self.book, [rows[0], row])
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = {item["source_file"]: item for item in pilot._read_review_rows(self.book)}
        self.assertIn("i_secondary", saved["secondary.pdf"]["candidate_statement"])
        self.assertNotIn("i_reset", saved["secondary.pdf"]["candidate_statement"])
        self.assertNotIn("i_secondary", saved["source.pdf"]["candidate_statement"])

    def test_missing_revision_and_cleared_text_are_not_replaced(self):
        rows = self.cached_description_candidates()
        rows[0]["source_sha256"] = "f" * 64
        rows[1]["candidate_statement"] = ""
        pilot._write_review_sheet(self.book, rows)
        before = pilot._read_review_rows(self.book)
        with patch("pymupdf.open", side_effect=AssertionError("No PDF fallback")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        after = pilot._read_review_rows(self.book)
        for original, saved in zip(before, after):
            self.assertEqual(saved["candidate_statement"], original["candidate_statement"])
            self.assertEqual(saved["machine_proposal_statement"], original["machine_proposal_statement"])
        self.assertTrue(pilot.crosscheck_figure_review(self.root, self.book)["interpretation_gap_count"])

    def test_source_normalization_preserves_quantities_and_figure_reference_meaning(self):
        source = "The threshold is\n10\ncycles. Figure 4 shows the reset relationship. [TO: UNIT] [END]"
        normalized = pilot._figure_source_body(source)
        self.assertIn("10 cycles", normalized)
        self.assertIn("Figure 4 shows the reset relationship", normalized)
        self.assertNotIn("[TO:", normalized)

    def test_supplementary_covers_metadata_is_not_descriptive_prose(self):
        source = (
            "[Covers: UPSTREAM_010]\n[Covers: UPSTREAM_020]\n"
            "The sampling phase shall be configurable with i_count values from 0 up to 63. "
            "This signal indicates the number of clocks that o_start shall stay high."
        )
        prose, units, omitted = pilot._compose_figure_source_records([{
            "record_id": "REQ_0100", "kind": "Requirement", "association": "paragraph_context",
            "spans": [{"page": 1, "start": 0, "end": len(source), "text": source}],
        }])
        self.assertIn("i_count values from 0 up to 63", prose)
        self.assertNotIn("Covers", prose)
        self.assertNotIn("shall", prose)
        self.assertTrue(units)
        self.assertTrue(omitted)

    def test_crosscheck_rejects_skipping_fallback_when_exact_caption_has_no_meaning(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        evidence_column = pilot.REVIEW_FIELDS.index("evidence_text") + 1
        fingerprint_column = pilot.REVIEW_FIELDS.index("evidence_sha256") + 1
        evidence = json.loads(sheet.cell(2, evidence_column).value)
        lookup = evidence["rag_description_lookup"]
        lookup["route"] = "exact_lexical"
        lookup["attempts"] = [{"stage": "exact_lexical", "matched_record_ids": []}]
        value = pilot._json(evidence)
        sheet.cell(2, evidence_column, value)
        sheet.cell(2, fingerprint_column, pilot._sha256_bytes(value.encode()))
        workbook.save(self.book)
        workbook.close()
        result = pilot.crosscheck_figure_review(self.root, self.book)
        self.assertEqual(result["status"], "FAIL")
        self.assertTrue(any("bypassed RAG fallback" in error for error in result["errors"]))

    def test_paragraph_context_cannot_fill_description_without_figure_bound_observations(self):
        rows = self.cached_description_candidates()
        self.book.with_name("figure_bound_interpretations.json").unlink()
        pilot._write_review_sheet(self.book, rows)
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        for original, saved in zip(rows, pilot._read_review_rows(self.book)):
            self.assertEqual(saved["candidate_statement"], original["candidate_statement"])
            evidence = json.loads(saved["evidence_text"])
            self.assertEqual(evidence["rag_description_lookup"]["role"], "retrieved_context_only")
            self.assertNotIn("descriptive_synthesis", evidence)

    def test_top_down_policy_is_required_by_loader_and_shared_callers(self):
        rows = self.cached_description_candidates()
        path = self.book.with_name("figure_bound_interpretations.json")
        payload = json.loads(path.read_text())
        payload["rule_id"] = "bypass-policy"
        path.write_text(json.dumps(payload), encoding="utf-8")
        pilot._write_review_sheet(self.book, rows)
        original_bytes = self.book.read_bytes()
        with self.assertRaisesRegex(ValueError, "current general policy"):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(self.book.read_bytes(), original_bytes)
        project = Path(__file__).resolve().parents[1]
        self.assertIn(pilot.FIGURE_DESCRIPTION_RULE, (project / ".github" / "copilot-instructions.md").read_text())
        self.assertIn(pilot.FIGURE_DESCRIPTION_RULE, (project / ".github" / "skills" / "workflow-stage-gate" / "SKILL.md").read_text())
        for script in ("workflow_gui.py", "review_pending_figures.py"):
            self.assertIn("compile_first_figure_draft", (project / "scripts" / script).read_text(encoding="utf-8-sig"))

    def test_crosscheck_rejects_replication_across_figures_but_allows_same_row_U_V(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)
        self.assertEqual(saved[0]["candidate_statement"], saved[0]["machine_proposal_statement"])
        self.assertEqual(pilot._cross_figure_replication_errors(saved), [])
        saved[1]["machine_proposal_statement"] = saved[0]["machine_proposal_statement"]
        saved[1]["candidate_statement"] = saved[0]["candidate_statement"]
        self.assertTrue(pilot._cross_figure_replication_errors(saved))
        for row in saved:
            row["machine_proposal_statement"] = "The control is enabled."
        self.assertTrue(pilot._cross_figure_replication_errors(saved))

    def test_interpretation_cannot_be_reassigned_to_another_figure_or_revision(self):
        rows = self.cached_description_candidates()
        proposals = pilot._load_bound_figure_interpretations(self.book)
        for modified in (dict(rows[0], figure_id=rows[1]["figure_id"]),
                         dict(rows[0], source_revision_id="other-revision")):
            with self.assertRaisesRegex(ValueError, "another source/revision/figure"):
                pilot._compose_bound_figure_description(
                    self.root, self.book, modified, proposals[rows[0]["figure_id"]],
                )

    def test_wrong_panel_cannot_pass_even_when_whole_page_image_matches(self):
        rows = self.cached_description_candidates()
        proposal = pilot._load_bound_figure_interpretations(self.book)[rows[0]["figure_id"]]
        proposal["panel_region"] = [0, 0.5, 1, 1]
        with self.assertRaisesRegex(ValueError, "different figure caption"):
            pilot._compose_bound_figure_description(self.root, self.book, rows[0], proposal)

    def test_explicit_visual_sequence_is_bound_as_evidence_not_only_its_comment(self):
        rows = self.cached_description_candidates()
        proposal = pilot._load_bound_figure_interpretations(self.book)[rows[0]["figure_id"]]
        proposal["observations"][0]["objects"] = ["the enable assertion first, then the ready indication"]
        proposal["observations"][0]["note"] = "The two edges are visible in this bounded panel."
        prose, synthesis = pilot._compose_bound_figure_description(self.root, self.book, rows[0], proposal)
        self.assertIn("first, then", prose)
        self.assertTrue(synthesis["units"][0]["fact_sha256"])

    def test_partial_text_caption_can_use_verified_layout_and_bound_panel_without_remapping(self):
        rows = self.cached_description_candidates()
        proposals = pilot._load_bound_figure_interpretations(self.book)
        reference = {
            "status": "partial_source_reference", "source_revision_check": "SHA-256 matches cached revision",
            "description_section": "5.1. Unit One", "description_records": [],
        }
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            fields = pilot._propose_rag_figure_description(
                self.root, rows[0], reference, workbook_path=self.book, bound_interpretations=proposals,
            )
        self.assertIn("i_slow_clock", fields["candidate_statement"])
        self.assertFalse(any("scope" in field or "mapping" in field for field in fields))
        self.assertEqual(pilot._propose_rag_figure_description(self.root, rows[0], reference), {})

    def test_revised_pending_observation_refreshes_only_its_machine_bound_figure(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        before = pilot._read_review_rows(self.book)
        path = self.book.with_name("figure_bound_interpretations.json")
        payload = json.loads(path.read_text())
        payload["figures"][rows[0]["figure_id"]]["observations"][0]["subject"] = "The control waveform"
        path.write_text(json.dumps(payload), encoding="utf-8")
        result = pilot.compile_first_figure_draft(self.root, self.book, "alex")
        after = pilot._read_review_rows(self.book)
        self.assertIn("The control waveform shows", after[0]["candidate_statement"])
        self.assertEqual(after[1], before[1])
        self.assertEqual(result["description_rewrites"], 1)
        self.assertEqual(result["approvals_granted"], 0)

    def test_crosscheck_rejects_foreign_unit_belonging_even_with_valid_text_hash(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        column = pilot.REVIEW_FIELDS.index("evidence_text") + 1
        evidence = json.loads(sheet.cell(2, column).value)
        evidence["descriptive_synthesis"]["units"][0]["figure_id"] = rows[1]["figure_id"]
        value = pilot._json(evidence)
        sheet.cell(2, column, value)
        sheet.cell(2, pilot.REVIEW_FIELDS.index("evidence_sha256") + 1, pilot._sha256_bytes(value.encode()))
        workbook.save(self.book)
        workbook.close()
        errors = pilot.crosscheck_figure_review(self.root, self.book)["errors"]
        self.assertTrue(any("belongs to another figure" in error for error in errors))

    def test_saved_approval_refresh_uses_shared_green_rule_without_refilling_cleared_reuse(self):
        row = dict(
            self.candidate("1"), figure_scope_level="block", figure_scope_node="Unit One",
            figure_scope_path="Unit One", requirement_scope_level="block",
            requirement_scope_node="Unit One", requirement_scope_path="Unit One",
            approved_classification="Digital", mapping_rationale="Explicit human scope.",
            translation_reviewer="Human reviewer",
        )
        pilot._write_review_sheet(self.book, [row])
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        for field in ("reuse_documents", "reuse_role"):
            sheet.cell(2, pilot.REVIEW_FIELDS.index(field) + 1).value = None
        for field in ("translation_review_decision", "mapping_review_decision"):
            sheet.cell(2, pilot.REVIEW_FIELDS.index(field) + 1, "approved")
        workbook.save(self.book)
        workbook.close()
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={"eligible_record_ids": []}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["reuse_documents"], "")
        self.assertEqual(saved["reuse_role"], "")
        self.assertEqual(saved["translation_review_decision"], "approved")
        self.assertEqual(saved["mapping_review_decision"], "approved")
        self.assertEqual(saved["translation_approval_fingerprint"], pilot._translation_binding(saved))
        self.assertEqual(saved["mapping_approval_fingerprint"], pilot._mapping_binding(saved))
        workbook = load_workbook(self.book)
        self.assertTrue(workbook[pilot.FIGURE_BASELINE].cell(2, len(pilot.REVIEW_FIELDS) + 1).value)
        sheet = workbook[pilot.FIGURE_SHEET]
        rules = next(rules for area, rules in sheet.conditional_formatting._cf_rules.items()
                     if str(area.sqref) == "AF2")
        self.assertEqual(rules[0].dxf.fill.fgColor.rgb, "FFC6EFCE")
        self.assertTrue(rules[0].stopIfTrue)
        self.assertEqual(rules[1].dxf.fill.fgColor.rgb, "FFF4B183")
        workbook.close()

    def scoped_review_row(self, key="1"):
        return dict(
            self.candidate(key), figure_scope_level="block", figure_scope_node="Unit One",
            figure_scope_path="Unit One", requirement_scope_level="block",
            requirement_scope_node="Unit One", requirement_scope_path="Unit One",
            approved_classification="Digital", mapping_rationale="Explicit human scope.",
            translation_reviewer="Human reviewer",
        )

    def review_gui(self):
        import workflow_gui

        gui = object.__new__(workflow_gui.WorkflowGUI)
        gui.root = Mock()
        gui.root.after.side_effect = lambda delay, callback: f"timer-{gui.root.after.call_count}"
        gui.is_running = False
        gui.append_log = Mock()
        gui._show_error = Mock()
        gui._foreground_request_id = 0
        return gui

    def test_saved_closed_approval_is_automatic_and_unchanged_workbook_is_not_rewritten(self):
        import workflow_gui

        pilot._write_review_sheet(self.book, [self.scoped_review_row(), self.scoped_review_row("2")])
        gui = self.review_gui()
        lock = self.book.with_name("~$" + self.book.name)
        lock.touch()
        with patch.object(workflow_gui, "REPO_ROOT", self.root), \
                patch.object(pilot, "prepare_descriptive_reuse", return_value={}), \
                patch.object(pilot, "refresh_saved_figure_review", wraps=pilot.refresh_saved_figure_review) as validate:
            gui._watch_saved_figure_review(self.book)
            workbook = load_workbook(self.book)
            workbook[pilot.FIGURE_SHEET]["AF2"] = "approved"
            workbook[pilot.FIGURE_SHEET]["AJ2"] = "approved"
            workbook.save(self.book)
            workbook.close()
            saved = self.book.read_bytes()
            gui.root.after.call_args.args[1]()
            validate.assert_not_called()
            self.assertEqual(self.book.read_bytes(), saved)
            lock.unlink()
            gui.is_running = True
            gui.root.after.call_args.args[1]()
            validate.assert_not_called()
            gui.is_running = False
            gui.root.after.call_args.args[1]()
            validate.assert_called_once_with(self.root, self.book)
            status = pilot.inspect_saved_figure_review(self.book)
            self.assertFalse(status["needs_validation"])
            self.assertEqual(status["validated_approval_count"], 1)
            self.assertFalse(status["invalid_approvals"])
            self.assertEqual(pilot._read_review_rows(self.book)[1]["translation_review_decision"], "pending_review")
            after = self.book.read_bytes()
            gui.root.after.call_args.args[1]()
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(self.book.read_bytes(), after)
            second_gui = self.review_gui()
            second_gui._watch_saved_figure_review(self.book)
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(self.book.read_bytes(), after)
            timer = gui._figure_review_watches[self.book]
            gui._cancel_figure_review_watches(Mock(widget=Mock()))
            gui.root.after_cancel.assert_not_called()
            gui._cancel_figure_review_watches(Mock(widget=gui.root))
            gui.root.after_cancel.assert_called_once_with(timer)
            self.assertFalse(gui._figure_review_watches)
        gui._show_error.assert_not_called()

    def test_default_validation_gui_watches_the_configured_workbook_without_opening_a_dialog(self):
        import workflow_gui

        pilot._write_review_sheet(self.book, [self.scoped_review_row()])
        marker = self.root / "config" / "validation_mode.json"
        marker.write_text(json.dumps({"mapping_workbook": str(self.book)}), encoding="utf-8")
        gui = self.review_gui()
        with patch.object(workflow_gui, "REPO_ROOT", self.root), \
                patch.object(workflow_gui, "VALIDATION_MODE_PATH", marker):
            gui._watch_default_figure_review()
        self.assertIn(self.book, gui._figure_review_watches)
        gui._show_error.assert_not_called()

    def test_invalid_saved_approval_stays_orange_and_is_reported_without_repeat_validation(self):
        import workflow_gui

        row = dict(self.scoped_review_row(), mapping_rationale="")
        no_reviewer = dict(self.scoped_review_row("2"), translation_reviewer="")
        pilot._write_review_sheet(self.book, [row, no_reviewer])
        workbook = load_workbook(self.book)
        for field in ("AF2", "AJ2", "AF3", "AJ3"):
            workbook[pilot.FIGURE_SHEET][field] = "approved"
        workbook.save(self.book)
        workbook.close()
        gui = self.review_gui()
        with patch.object(workflow_gui, "REPO_ROOT", self.root), \
                patch.object(pilot, "prepare_descriptive_reuse", return_value={}), \
                patch.object(pilot, "refresh_saved_figure_review", wraps=pilot.refresh_saved_figure_review) as validate:
            gui._watch_saved_figure_review(self.book)
            status = pilot.inspect_saved_figure_review(self.book)
            self.assertFalse(status["needs_validation"])
            self.assertEqual(status["validated_approval_count"], 0)
            self.assertIn("rationale", str(status["invalid_approvals"]))
            self.assertIn("reviewer", str(status["invalid_approvals"]))
            gui._show_error.assert_called_once()
            before = self.book.read_bytes()
            gui.root.after.call_args.args[1]()
            self.assertEqual(self.book.read_bytes(), before)
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(gui._show_error.call_count, 1)
        workbook = load_workbook(self.book)
        self.assertFalse(workbook[pilot.FIGURE_BASELINE].cell(2, len(pilot.REVIEW_FIELDS) + 1).value)
        workbook.close()

    def test_automatic_validation_failure_is_reported_once_and_retries_only_a_new_save(self):
        import workflow_gui

        pilot._write_review_sheet(self.book, [self.scoped_review_row()])
        workbook = load_workbook(self.book)
        workbook[pilot.FIGURE_SHEET]["AF2"] = "approved"
        workbook.save(self.book)
        workbook.close()
        before = self.book.read_bytes()
        gui = self.review_gui()
        with patch.object(workflow_gui, "REPO_ROOT", self.root), \
                patch.object(pilot, "prepare_descriptive_reuse", return_value={}), \
                patch.object(pilot, "refresh_saved_figure_review", wraps=pilot.refresh_saved_figure_review,
                             side_effect=ValueError("Conflicting U/V edits")) as validate:
            gui._watch_saved_figure_review(self.book)
            gui.root.after.call_args.args[1]()
            gui._show_error.assert_called_once()
            self.assertEqual(validate.call_count, 1)
            self.assertEqual(self.book.read_bytes(), before)
            workbook = load_workbook(self.book)
            workbook[pilot.FIGURE_SHEET]["AG2"] = "Corrected human reviewer"
            workbook.save(self.book)
            workbook.close()
            validate.side_effect = None
            gui.root.after.call_args.args[1]()
            self.assertEqual(validate.call_count, 2)
            self.assertFalse(pilot.inspect_saved_figure_review(self.book)["needs_validation"])
            gui._show_error.assert_called_once()

    def test_common_excel_opener_registers_the_automatic_observer(self):
        import workflow_gui

        gui = self.review_gui()
        gui._watch_saved_figure_review = Mock()
        gui._activate_existing_excel_workbook = Mock(return_value="same_path")
        gui._open_mapping_workbook(self.book)
        gui._watch_saved_figure_review.assert_called_once_with(self.book)

    def test_saved_review_refresh_preserves_superseded_rows_and_their_rationale(self):
        pilot._write_review_sheet(self.book, [self.scoped_review_row(), self.scoped_review_row("2")])
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        sheet.cell(3, pilot.REVIEW_FIELDS.index("record_state") + 1, "superseded")
        sheet.cell(3, pilot.REVIEW_FIELDS.index("description_rationale") + 1, "Preserved historical rationale.")
        workbook.save(self.book)
        workbook.close()
        before = pilot._read_review_rows(self.book)[1]
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={}):
            result = pilot.refresh_saved_figure_review(self.root, self.book)
        self.assertEqual(pilot._read_review_rows(self.book)[1], before)
        self.assertEqual(result["approval_status"]["active_review_count"], 1)

    def test_refresh_saved_review_only_reloads_the_window_and_preserves_workbook_bytes(self):
        import tkinter as tk
        from tkinter import ttk
        import workflow_gui
        from wrapped_review_table import WrappedReviewTable

        pilot._write_review_sheet(self.book, [self.scoped_review_row()])
        root = tk.Tk()
        root.withdraw()
        gui = self.review_gui()
        gui.root = root
        gui._watch_saved_figure_review = Mock()
        try:
            with patch.object(pilot, "refresh_saved_figure_review") as validate:
                gui._show_figure_image_review_dialog(self.book)
                workbook = load_workbook(self.book)
                workbook[pilot.FIGURE_SHEET]["U2"] = "New saved review statement."
                workbook[pilot.FIGURE_SHEET]["V2"] = "New saved review statement."
                workbook.save(self.book)
                workbook.close()
                before = self.book.read_bytes()

                def descendants(widget):
                    for child in widget.winfo_children():
                        yield child
                        yield from descendants(child)

                table = next(widget for widget in descendants(root) if isinstance(widget, WrappedReviewTable))
                key = pilot._read_review_rows(self.book)[0]["candidate_id"]
                table.select(key)
                button = next(widget for widget in descendants(root)
                              if isinstance(widget, ttk.Button) and widget.cget("text") == "Refresh Saved Review")
                button.invoke()
                validate.assert_not_called()
                self.assertEqual(self.book.read_bytes(), before)
                self.assertEqual(table.selection(), (key,))
                self.assertTrue(any(isinstance(widget, ttk.Label)
                                    and widget.cget("text") == "New saved review statement."
                                    for widget in descendants(root)))
        finally:
            root.destroy()

    def test_U_is_editable_colored_and_AS_opens_complete_protected_context(self):
        row = dict(self.candidate("1"), source_context="Source context line.\n" * 800)
        pilot._write_review_sheet(self.book, [row])
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        self.assertFalse(sheet["U2"].protection.locked)
        self.assertTrue(sheet["V2"].protection.locked)
        self.assertTrue(sheet["AS2"].protection.locked)
        self.assertFalse(sheet.protection.selectLockedCells)
        self.assertFalse(sheet.protection.formatRows)
        self.assertIsNotNone(sheet["AS2"].hyperlink)
        path = self.book.parent / sheet["AS2"].hyperlink.target
        self.assertEqual(path.read_text(encoding="utf-8"), sheet["AS2"].value)
        rules = next(rules for area, rules in sheet.conditional_formatting._cf_rules.items()
                     if str(area.sqref) == "U2")
        self.assertEqual(rules[0].dxf.fill.fgColor.rgb, "FFC6EFCE")
        self.assertEqual(rules[1].dxf.fill.fgColor.rgb, "FFF4B183")
        self.assertIn("FigureBaseline_machine_proposal_statement", rules[0].formula[0])
        workbook.close()

    def test_U_edit_syncs_V_preserves_generated_evidence_and_survives_compiler(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        original = pilot._read_review_rows(self.book)[0]
        workbook = load_workbook(self.book)
        workbook[pilot.FIGURE_SHEET]["U2"] = "The reviewer clarifies this timing sequence."
        workbook.save(self.book)
        workbook.close()
        self.assertTrue(any(finding["issue_type"] == "unsynchronized_review_text"
                            for finding in pilot._review_errors(self.book)))
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["candidate_statement"], "The reviewer clarifies this timing sequence.")
        self.assertEqual(saved["candidate_statement"], saved["machine_proposal_statement"])
        override = json.loads(saved["evidence_text"])["review_text_override"]
        self.assertEqual(override["generated_statement"], original["machine_proposal_statement"])
        self.assertEqual(pilot.crosscheck_figure_review(self.root, self.book)["status"], "PASS")
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(pilot._read_review_rows(self.book)[0]["candidate_statement"], saved["candidate_statement"])

    def test_U_change_invalidates_old_approvals_then_explicit_reapproval_restores_green(self):
        rows = self.cached_description_candidates()
        pilot._write_review_sheet(self.book, rows)
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        sheet["AF2"] = "approved"
        sheet["AJ2"] = "approved"
        workbook.save(self.book)
        workbook.close()
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        workbook = load_workbook(self.book)
        self.assertTrue(workbook[pilot.FIGURE_BASELINE].cell(2, len(pilot.REVIEW_FIELDS) + 1).value)
        workbook[pilot.FIGURE_SHEET]["U2"] = "The reviewer updates the ordered signal explanation."
        workbook.save(self.book)
        workbook.close()
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["translation_review_decision"], "pending_review")
        self.assertEqual(saved["mapping_review_decision"], "pending_review")
        workbook = load_workbook(self.book)
        workbook[pilot.FIGURE_SHEET]["AF2"] = "approved"
        workbook[pilot.FIGURE_SHEET]["AJ2"] = "approved"
        workbook.save(self.book)
        workbook.close()
        with patch.object(pilot, "prepare_descriptive_reuse", return_value={}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        workbook = load_workbook(self.book)
        self.assertTrue(workbook[pilot.FIGURE_BASELINE].cell(2, len(pilot.REVIEW_FIELDS) + 1).value)
        workbook.close()

    def test_conflicting_U_V_edits_fail_without_overwriting_saved_workbook(self):
        pilot._write_review_sheet(self.book, [self.candidate("1")])
        workbook = load_workbook(self.book)
        workbook[pilot.FIGURE_SHEET]["U2"] = "Human text A."
        workbook[pilot.FIGURE_SHEET]["V2"] = "Independent human text B."
        workbook.save(self.book)
        workbook.close()
        before = self.book.read_bytes()
        with self.assertRaisesRegex(ValueError, "Conflicting U/V"):
            pilot.refresh_saved_figure_review(self.root, self.book)
        self.assertEqual(self.book.read_bytes(), before)

    def contextual_timing_proposal(self):
        from retrieval.source_context import retrieve_page_evidence

        row = self.cached_description_candidates()[0]
        proposal = pilot._load_bound_figure_interpretations(self.book)[row["figure_id"]]
        proposal["description_style"] = pilot.FIGURE_DESCRIPTION_STYLE
        proposal["observations"] = [{
            "observation_id": "enable-to-ready", "basis": "depicted_in_bound_panel",
            "subject": "The startup interval", "action": "extend",
            "objects": ["from i_reset rising to o_enable high, lasting at least 10 cycles of i_slow_clock"],
            "sequence_steps": ["i_reset rising", "o_enable high"],
            "timing_intervals": [{
                "start_event": "i_reset rising", "end_event": "o_enable high",
                "duration": "at least 10 cycles", "clock_reference": "i_slow_clock",
                "supporting_record_ids": ["REQ_0100"],
            }],
            "note": "The enable-to-ready sequence and clock reference are explicitly bound.",
        }]
        cached = retrieve_page_evidence(
            self.root / "artifacts" / "rag" / "rag_index.sqlite",
            row["source_file"], row["source_sha256"], 1,
        )
        proposal["observations"][0]["source_support"] = [{
            "record_id": "REQ_0100", "page": 1, "start": 0, "end": len(cached["text"]),
            "text_sha256": pilot._sha256_bytes(cached["text"].encode("utf-8")),
            "correspondence": "Explicit start condition, cycle count, clock and completion event.",
        }]
        return row, proposal

    def test_contextual_timing_preserves_sequence_endpoints_clock_and_source(self):
        row, proposal = self.contextual_timing_proposal()
        prose, synthesis = pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        for expected in ("i_reset rising", "o_enable high", "at least 10 cycles", "i_slow_clock"):
            self.assertIn(expected, prose)
        self.assertEqual(synthesis["description_style"], pilot.FIGURE_DESCRIPTION_STYLE)
        self.assertEqual(synthesis["contextual_support"][0]["record_id"], "REQ_0100")
        proposal["observations"][0]["objects"] = ["at least 10 cycles of i_slow_clock without named endpoints"]
        with self.assertRaisesRegex(ValueError, "omits its start_event"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)

    def test_contextual_timing_rejects_inventory_and_reordered_signal_sequence(self):
        row, proposal = self.contextual_timing_proposal()
        proposal["observations"][0]["sequence_steps"] = []
        with self.assertRaisesRegex(ValueError, "ordered signal sequence"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        proposal["observations"][0]["sequence_steps"] = ["o_enable high", "i_reset rising"]
        with self.assertRaisesRegex(ValueError, "reordered"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)

    def test_contextual_FSM_preserves_directed_connections_conditions_and_actions(self):
        row = self.cached_description_candidates()[0]
        proposal = pilot._load_bound_figure_interpretations(self.book)[row["figure_id"]]
        proposal.update(description_style=pilot.FIGURE_DESCRIPTION_STYLE, figure_type="fsm")
        proposal["observations"] = [{
            "observation_id": "transition", "basis": "depicted_in_bound_panel",
            "subject": "The state machine", "action": "transition",
            "objects": ["from WAIT to RUN when ready, clearing the counter"],
            "state_transitions": [{"source_state": "WAIT", "target_state": "RUN",
                                   "condition": "ready", "action": "clearing the counter"}],
            "note": "The synthetic transition has an explicitly labelled guard and action.",
        }]
        prose, _ = pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        self.assertIn("WAIT to RUN when ready, clearing the counter", prose)
        proposal["observations"][0]["objects"] = ["from WAIT to RUN when ready"]
        with self.assertRaisesRegex(ValueError, "transition action"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        proposal["observations"][0]["state_transitions"] = []
        with self.assertRaisesRegex(ValueError, "directed state connections"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)

    def test_math_transcription_is_machine_readable_and_does_not_invent_fixed_point_semantics(self):
        algorithm = {
            "equations": [
                {"equation_id": "one", "lhs": "E[6:0]", "rhs": "-0.5 * X[15:9]", "explanation": "First literal expression."},
                {"equation_id": "two", "lhs": "E[6:0]", "rhs": "0.5 * (Y[15:9] - ...)", "explanation": "Second conflicting, incomplete source expression."},
            ],
            "symbols": [{"name": "E[6:0]", "meaning": "Literal source error slice."}],
            "numeric_semantics": {}, "source_issues": ["Source sign inconsistency needs review."],
        }
        text, model = pilot._render_math_algorithm(algorithm)
        self.assertIn("E[6:0] = -0.5 * X[15:9]", text)
        self.assertEqual(model["implementation_status"], "NOT_READY")
        self.assertTrue(any("Conflicting repeated" in issue for issue in model["blockers"]))
        self.assertTrue(any("ellipsis" in issue for issue in model["blockers"]))
        self.assertIn("rounding: UNRESOLVED", text)
        with self.assertRaisesRegex(ValueError, "cannot declare"):
            pilot._render_math_algorithm(dict(algorithm, implementation_status="READY"))

    def behavioral_proposal(self):
        row = self.cached_description_candidates()[0]
        proposal = pilot._load_bound_figure_interpretations(self.book)[row["figure_id"]]
        explanation = (
            "WAIT is the configuration hub; RUN performs acquisition. "
            "WAIT to RUN starts acquisition when ready. Configuration selects the channel. "
            "Completion returns to WAIT; repetition loops in RUN. Results pass to the output interface. "
            "The exit counter is not shown."
        )
        proposal.update(figure_type="flowchart", observations=[{
            "observation_id": "behavior", "basis": "depicted_in_bound_panel",
            "subject": "The procedure", "action": "show", "objects": [explanation],
            "note": "Synthetic panel-bound functional/path observations.",
        }], behavioral_model={
            "rule_id": pilot.FIGURE_BEHAVIOR_RULE,
            "components": [
                {"name": "WAIT", "role": "configuration hub", "observation_id": "behavior"},
                {"name": "RUN", "role": "performs acquisition", "observation_id": "behavior"},
            ],
            "links": [{
                "source": "WAIT", "target": "RUN", "kind": "control",
                "relationship": "WAIT to RUN", "effect": "starts acquisition",
                "condition": "ready", "observation_id": "behavior",
            }],
            "coverage": {aspect: [{"observation_id": "behavior", "explanation": claim}] for aspect, claim in (
                ("entry_exit", "Completion returns to WAIT"),
                ("configuration", "Configuration selects the channel"),
                ("loops", "repetition loops in RUN"),
                ("interfaces", "Results pass to the output interface"),
                ("limitations", "The exit counter is not shown"),
            )},
        })
        return row, proposal

    def test_behavioral_inventory_cannot_replace_roles_paths_guards_or_effects(self):
        row, proposal = self.behavioral_proposal()
        text, synthesis = pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        self.assertIn("configuration hub", text)
        self.assertEqual(synthesis["behavioral_checks"]["directed_links"], 1)
        for omitted in ("configuration hub", "starts acquisition", "ready", "Completion returns to WAIT"):
            broken = copy.deepcopy(proposal)
            broken["observations"][0]["objects"][0] = broken["observations"][0]["objects"][0].replace(omitted, "")
            with self.subTest(omitted=omitted), self.assertRaisesRegex(ValueError, "omits a bound"):
                pilot._compose_bound_figure_description(self.root, self.book, row, broken)
        broken = copy.deepcopy(proposal)
        broken["behavioral_model"]["links"] = []
        with self.assertRaisesRegex(ValueError, "directed links"):
            pilot._compose_bound_figure_description(self.root, self.book, row, broken)

    def test_behavioral_source_semantics_need_corroboration_and_timing_is_protected(self):
        row, proposal = self.behavioral_proposal()
        proposal["behavioral_model"]["source_semantics"] = [{
            "observation_id": "behavior", "meaning": "Completion returns to WAIT",
        }]
        with self.assertRaisesRegex(ValueError, "cached source corroboration"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        proposal["figure_type"] = "timing"
        proposal.pop("behavioral_model")
        text, _ = pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        proposal["behavioral_model"] = {"rule_id": pilot.FIGURE_BEHAVIOR_RULE}
        with self.assertRaisesRegex(ValueError, "cannot replace timing"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)

    def test_authorized_behavioral_update_requires_reapproval_and_preserves_other_rows(self):
        row, proposal = self.behavioral_proposal()
        row.update(translation_review_decision="approved", translation_reviewer="human",
                   translation_reviewed_at="2026-01-01", translation_approval_fingerprint=pilot._translation_binding(row))
        row.update(mapping_review_decision="approved", mapping_reviewer="mapper",
                   mapping_reviewed_at="2026-01-01", figure_scope_level="block", figure_scope_node="Unit One",
                   figure_scope_path="Digital / Unit One", requirement_scope_level="block",
                   requirement_scope_node="Unit One", requirement_scope_path="Digital / Unit One",
                   approved_classification="Digital", mapping_rationale="Keep this mapping.")
        row["mapping_approval_fingerprint"] = pilot._mapping_binding(row)
        other = self.candidate("3")
        other["description_rationale"] = "Keep the reviewer rationale."
        pilot._write_review_sheet(self.book, [row, other])
        before = {item["candidate_id"]: item for item in pilot._read_review_rows(self.book)}
        (self.root / "config" / "validation_mode.json").write_text("{}", encoding="utf-8")
        unchanged = self.book.read_bytes()
        result = pilot.compile_deterministic_figure_review(
            self.root, self.book, "actor", candidate_ids=(row["candidate_id"],),
        )
        self.assertIn("reapproval authorization", result["skipped"][0]["reason"])
        self.assertEqual(self.book.read_bytes(), unchanged)
        result = pilot.compile_deterministic_figure_review(
            self.root, self.book, "actor", candidate_ids=(row["candidate_id"],), authorize_reviewed_updates=True,
        )
        after = {item["candidate_id"]: item for item in pilot._read_review_rows(self.book)}
        changed = after[row["candidate_id"]]
        self.assertEqual(changed["translation_review_decision"], "pending_review")
        self.assertEqual(changed["translation_approval_fingerprint"], "")
        self.assertEqual(changed["translation_reviewer"], "human")
        self.assertEqual(changed["translation_reviewed_at"], "2026-01-01")
        self.assertEqual(changed["mapping_review_decision"], "pending_review")
        self.assertEqual(changed["mapping_approval_fingerprint"], "")
        self.assertEqual(changed["mapping_reviewer"], "mapper")
        self.assertEqual(changed["mapping_rationale"], "Keep this mapping.")
        self.assertEqual(after[other["candidate_id"]], before[other["candidate_id"]])
        self.assertEqual(result["unrelated_rows_identical"], 1)
        history = self.book.with_name("approval_history.jsonl").read_text(encoding="utf-8")
        self.assertIn("deterministic_pixel_description_replaced", history)
        self.assertIn('"previous_row"', history)

    def test_authorized_behavioral_updates_cannot_retype_timing_or_mathematical_payloads(self):
        row, proposal = self.behavioral_proposal()
        (self.root / "config" / "validation_mode.json").write_text("{}", encoding="utf-8")
        for prior_type, math in (("timing", {}), ("diagram", {"equations": []})):
            protected = dict(row, figure_type="fsm", description_rationale="Keep the existing payload.")
            protected["evidence_text"] = json.dumps({
                "caption": "Figure 1: Example diagram",
                "descriptive_synthesis": {
                    "interpretation": {"figure_type": prior_type, "aspects": {}},
                    "math_algorithm": math,
                },
            })
            pilot._write_review_sheet(self.book, [protected])
            before = self.book.read_bytes()
            result = pilot.compile_deterministic_figure_review(
                self.root, self.book, "actor", candidate_ids=(row["candidate_id"],), authorize_reviewed_updates=True,
            )
            self.assertIn("outside behavioral correction", result["skipped"][0]["reason"])
            self.assertEqual(self.book.read_bytes(), before)

    def test_formula_IO_correspondence_uses_exact_ports_widths_and_bit_slices(self):
        row = self.candidate("1")
        pages = {
            1: {"text": "sample_in input [word_bits-1:0] data from converter\n"
                        "error_out output [6:0] calibration result\n"},
            2: {"text": "word_bits int 16\n"},
        }
        algorithm = {
            "equations": [{"lhs": "ERROR1[6:0]", "rhs": "0.5 * SAMPLE1[15:9]"}],
            "io_correspondence": [
                {"port": "sample_in", "direction": "input", "declared_type": "[word_bits-1:0]",
                 "width": 16, "page": 1, "width_parameter": {"name": "word_bits", "page": 2},
                 "formula_signals": ["SAMPLE1[15:9]"], "binding_kind": "source_intermediate"},
                {"port": "error_out", "direction": "output", "declared_type": "[6:0]",
                 "width": 7, "page": 1, "formula_signals": ["ERROR1[6:0]"]},
            ],
        }
        with patch("retrieval.source_context.retrieve_page_evidence",
                   side_effect=lambda database, source, sha, page: pages[page]):
            model = pilot._resolve_math_io_bindings(self.root / "rag.sqlite", row, algorithm)
            self.assertEqual(model["io_correspondence_status"], "MATCHED_IO_WITH_EXPLICIT_INTERMEDIATE_CONTEXT")
            self.assertEqual(model["io_correspondence"][1]["verification"], "MATCHED_EXACT_RAG_IO_ROW")
            wrong = copy.deepcopy(algorithm)
            wrong["io_correspondence"][1]["port"] = "invented_similar_output"
            with self.assertRaisesRegex(ValueError, "one exact I/O-list signal"):
                pilot._resolve_math_io_bindings(self.root / "rag.sqlite", row, wrong)
            wrong = copy.deepcopy(algorithm)
            wrong["io_correspondence"][1]["width"] = 8
            with self.assertRaisesRegex(ValueError, "resolved width mismatch"):
                pilot._resolve_math_io_bindings(self.root / "rag.sqlite", row, wrong)
            wrong = copy.deepcopy(algorithm)
            wrong["io_correspondence"][1]["formula_signals"] = ["ERROR1[7:0]"]
            with self.assertRaisesRegex(ValueError, "outside its I/O signal width"):
                pilot._resolve_math_io_bindings(self.root / "rag.sqlite", row, wrong)

    def test_bounded_index_ellipsis_is_explained_without_inventing_signal_names(self):
        algorithm = {
            "equations": [{"equation_id": "last", "lhs": "RESULT0[6:0]",
                           "rhs": "0.5 * (-DATA0[15:9] - RESULT1[6:0] - ... - RESULT8[6:0])",
                           "explanation": "Literal indexed source recurrence."}],
            "symbols": [{"name": "RESULTx", "meaning": "Numbered source result family."}],
            "ellipsis_description": "The intervening RESULT indices run from 1 through 8.",
            "numeric_semantics": {key: "Described only as far as the source specifies."
                                  for key in ("signedness", "widths", "rounding", "overflow",
                                              "update_order", "initialization")},
        }
        text, model = pilot._render_math_algorithm(algorithm)
        self.assertIn("intervening RESULT indices", text)
        self.assertFalse(any("ellipsis" in issue for issue in model["blockers"]))

    def test_quality_review_includes_every_description_without_using_approval_as_completeness(self):
        row = dict(self.candidate("1"), translation_review_decision="approved",
                   mapping_review_decision="approved", figure_type="timing")
        quality = pilot._figure_description_quality(row)
        self.assertEqual(quality["status"], "REQUIRES_REVIEW")
        self.assertTrue(quality["gaps"])
        self.assertFalse(quality["source_completeness_approved"])

    def test_resolved_GAP_requires_observed_signals_intervals_and_source_quantities(self):
        row, proposal = self.contextual_timing_proposal()
        proposal["signals_described"] = ["i_reset", "o_enable"]
        proposal["covered_aspects"] = {
            aspect: ["enable-to-ready"] for aspect in pilot.INTERPRETATION_ASPECTS["timing"]
        }
        prose, synthesis = pilot._compose_bound_figure_description(self.root, self.book, row, proposal)
        saved = dict(row, candidate_statement=prose, machine_proposal_statement=prose,
                     evidence_text=json.dumps({"descriptive_synthesis": synthesis}))
        self.assertEqual(pilot._interpretation_findings([saved]), [])
        proposal["observations"][0]["objects"] = [
            "from i_reset rising to o_enable high, lasting at least 99 cycles of i_slow_clock"
        ]
        proposal["observations"][0]["timing_intervals"][0]["duration"] = "at least 99 cycles"
        with self.assertRaisesRegex(ValueError, "not corroborated"):
            pilot._compose_bound_figure_description(self.root, self.book, row, proposal)

    def test_shared_context_support_references_are_resolved_without_project_branches(self):
        rows = self.cached_description_candidates()
        path = self.book.with_name("figure_bound_interpretations.json")
        data = json.loads(path.read_text())
        data["record_supports"] = {"shared-record": {"record_id": "REQ_TEST", "page": 1}}
        data["figures"][rows[0]["figure_id"]]["observations"][0]["source_support_ids"] = ["shared-record"]
        path.write_text(json.dumps(data), encoding="utf-8")
        proposal = pilot._load_bound_figure_interpretations(self.book)[rows[0]["figure_id"]]
        self.assertEqual(proposal["observations"][0]["source_support"][0]["record_id"], "REQ_TEST")
        data["figures"][rows[0]["figure_id"]]["observations"][0]["source_support_ids"] = ["missing"]
        path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "unknown contextual source support"):
            pilot._load_bound_figure_interpretations(self.book)

    def test_first_draft_uses_exact_database_mappings_without_approving(self):
        description = self.candidate("1")
        requirement = self.candidate("2", content_class="Requirement")
        approved = dict(self.candidate("3"), translation_review_decision="approved",
                        mapping_review_decision="approved", translation_reviewer="Existing reviewer")
        rejected = dict(self.candidate("4"), mapping_review_decision="rejected")
        unknown = self.candidate("5", source_ids="REQ_UNKNOWN")
        pilot._write_review_sheet(self.book, [description, requirement, approved, rejected, unknown])
        before = {row["candidate_id"]: row for row in pilot._read_review_rows(self.book)}
        digest = pilot._decision_sheet_digest(self.book)[0]
        db_bytes = self.database.read_bytes()
        result = pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = {row["candidate_id"]: row for row in pilot._read_review_rows(self.book)}
        row = saved[description["candidate_id"]]
        self.assertEqual(row["content_class"], "Description")
        self.assertEqual(row["proposal_kind"], "additional_evidence")
        self.assertEqual(row["requirement_scope_node"], "Unit One")
        self.assertEqual(row["approved_classification"], "Digital")
        self.assertEqual(row["reuse_documents"], "IPOS")
        self.assertIn("DB mapping map-one", row["mapping_rationale"])
        self.assertEqual(row["translation_reviewer"], "alex")
        self.assertEqual(row["translation_review_decision"], "pending_review")
        self.assertEqual(row["mapping_review_decision"], "pending_review")
        self.assertEqual(row["translation_approval_fingerprint"], "")
        self.assertEqual(row["mapping_approval_fingerprint"], "")
        self.assertEqual(saved[approved["candidate_id"]], before[approved["candidate_id"]])
        self.assertEqual(saved[rejected["candidate_id"]], before[rejected["candidate_id"]])
        self.assertEqual(saved[requirement["candidate_id"]]["content_class"], "Requirement")
        self.assertEqual(saved[requirement["candidate_id"]]["proposal_kind"], "new_requirement")
        self.assertEqual(saved[unknown["candidate_id"]]["requirement_scope_node"], "")
        self.assertEqual(result["preserved_reviewed_rows"], 2)
        self.assertEqual(result["approvals_granted"], 0)
        self.assertEqual(len(result["unresolved"]), 1)
        self.assertTrue(Path(result["backup"]).is_file())
        self.assertEqual(pilot._decision_sheet_digest(self.book)[0], digest)
        self.assertEqual(self.database.read_bytes(), db_bytes)
        bytes_after = self.book.read_bytes()
        repeated = pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(repeated["updated_rows"], 0)
        self.assertEqual(self.book.read_bytes(), bytes_after)

    def test_repeat_draft_preserves_manual_changes_and_cleared_values(self):
        row = self.candidate("1")
        pilot._write_review_sheet(self.book, [row])
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        edits = {
            "requirement_scope_node": "Unit Two", "approved_classification": "Analog",
            "mapping_rationale": "Human scope rationale.", "proposal_kind": "proposed_revision",
            "translation_reviewer": None, "mapping_reviewer": None,
        }
        for field, value in edits.items():
            sheet.cell(2, pilot.REVIEW_FIELDS.index(field) + 1).value = value
        workbook.save(self.book)
        workbook.close()
        before = pilot._read_review_rows(self.book)[0]
        pilot.compile_first_figure_draft(self.root, self.book, "other-user")
        after = pilot._read_review_rows(self.book)[0]
        self.assertTrue(all(after[field] == value for field, value in before.items() if field != "mapping_reference"))

    def test_refresh_validates_saved_choices_without_running_another_mapping_strategy(self):
        row = dict(self.candidate("1"), figure_scope_node="Unit Two", requirement_scope_node="Unit Two",
                   approved_classification="Analog", mapping_rationale="Human context mapping.")
        pilot._write_review_sheet(self.book, [row])
        before = pilot._read_review_rows(self.book)[0]
        with patch.object(pilot, "_propose_review_mappings", side_effect=AssertionError("Refresh must not remap")), \
                patch.object(pilot, "prepare_descriptive_reuse", return_value={"eligible_record_ids": []}):
            pilot.refresh_saved_figure_review(self.root, self.book)
        saved = pilot._read_review_rows(self.book)[0]
        for field in ("figure_scope_node", "requirement_scope_node", "approved_classification", "mapping_rationale"):
            self.assertEqual(saved[field], before[field])

    def test_first_draft_fills_scope_from_revision_bound_RAG_heading(self):
        from retrieval.source_evidence import cache_pdf_source

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "5.1. Unit One integration")
            page.insert_text((40, 100), "Figure 1: Example diagram")
            document.save(self.source.path)
        row = self.candidate("1", source_ids="")
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite",
            self.source.path, self.source.relative_path,
        )
        row["source_sha256"] = cached["sha256"]
        row["evidence_sha256"] = pilot._sha256_bytes(row["evidence_text"].encode("utf-8"))
        pilot._write_review_sheet(self.book, [row])
        with patch("pymupdf.open", side_effect=AssertionError("RAG draft must not reopen PDF")):
            pilot_proposal = copy.deepcopy(row)
            pilot._propose_review_mappings(self.root, self.book, [pilot_proposal])
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)[0]
        for field in ("figure_scope_node", "requirement_scope_node", "approved_classification", "mapping_rationale"):
            self.assertEqual(saved[field], pilot_proposal[field])
        self.assertEqual(saved["requirement_scope_node"], "Unit One")
        self.assertEqual(saved["requirement_scope_level"], "block")
        self.assertEqual(saved["approved_classification"], "Digital")
        self.assertIn("RAG heading 5.1", saved["mapping_rationale"])
        self.assertEqual(saved["translation_review_decision"], "pending_review")
        self.assertEqual(saved["mapping_review_decision"], "pending_review")

    def test_explicit_reuse_proposal_keeps_system_scope_and_text_approval(self):
        from retrieval.source_evidence import cache_pdf_source

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "5.1. Digital Architecture Overview")
            page.insert_text((40, 100), "Figure 1: Example diagram")
            document.save(self.source.path)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", self.source.path, self.source.relative_path,
        )
        row = self.candidate("1", source_ids="")
        row.update(
            source_sha256=cached["sha256"], proposal_kind="additional_evidence",
            approved_classification="System", mapping_rationale="Reviewed system context.",
            figure_scope_level="system", figure_scope_node="System", figure_scope_path="System",
            requirement_scope_level="system", requirement_scope_node="System", requirement_scope_path="System",
            reuse_documents="SRS", reuse_role="context",
            translation_review_decision="approved", mapping_review_decision="approved",
            translation_reviewer="reviewer", mapping_reviewer="reviewer",
            translation_reviewed_at=pilot._now(), mapping_reviewed_at=pilot._now(),
        )
        row["translation_approval_fingerprint"] = pilot._translation_binding(row)
        row["mapping_approval_fingerprint"] = pilot._mapping_binding(row)
        pilot._write_review_sheet(self.book, [row])
        before = pilot._read_review_rows(self.book)[0]
        with patch("pymupdf.open", side_effect=AssertionError("RAG-only proposal")):
            result = pilot.compile_first_figure_draft(
                self.root, self.book, "alex", propose_reuse_ids=(row["candidate_id"],),
            )
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["requirement_scope_node"], "System")
        self.assertEqual(saved["figure_scope_node"], "System")
        self.assertEqual(saved["approved_classification"], "System")
        self.assertEqual(saved["mapping_rationale"], before["mapping_rationale"])
        self.assertEqual(saved["candidate_statement"], before["candidate_statement"])
        self.assertEqual(saved["reuse_documents"], "SRS,DRS")
        self.assertEqual(saved["translation_review_decision"], "approved")
        self.assertEqual(saved["translation_approval_fingerprint"], before["translation_approval_fingerprint"])
        self.assertEqual(saved["mapping_review_decision"], "pending_review")
        self.assertEqual(saved["mapping_approval_fingerprint"], "")
        self.assertEqual(result["approvals_granted"], 0)

    def test_broad_hierarchy_proposal_requires_verified_located_RAG_and_existing_level(self):
        reference = {
            "status": "source_reference_found", "source_revision_check": "SHA-256 matches cached revision",
            "caption_span": {"start": 10, "end": 30}, "heading_chain": [],
            "source_file": "source.pdf", "page": 3, "caption": "Figure 1: Product overview",
            "section": "2. Product context", "mapped_target_references": [],
            "paragraph_context_nodes": ["Unit One", "Unit Two"],
        }
        catalogue = {"System", "Digital", "Analog", "Unit One", "Unit Two"}
        proposal = pilot._scope_from_rag_reference(reference, catalogue, {}, {})
        self.assertEqual(proposal["node"], "System")
        self.assertEqual(proposal["proposal_precision"], "hierarchy_only")
        self.assertIn("not an inferred block owner", proposal["rationale"])
        reference["mapped_target_references"] = [{"node": "Unit One"}, {"node": "Unit Two"}]
        reference["paragraph_context_nodes"] = []
        proposal = pilot._scope_from_rag_reference(
            reference, catalogue, {"Unit One": {"Digital"}, "Unit Two": {"Digital"}}, {},
        )
        self.assertEqual(proposal["node"], "Digital")
        self.assertEqual(proposal["candidate_nodes"], ["Unit One", "Unit Two"])
        for modified, choices in (
            (dict(reference, source_revision_check="NOT_CHECKED"), catalogue),
            (dict(reference, caption_span=None), catalogue),
            (dict(reference, status="partial_source_reference"), catalogue),
            (reference, {"Unit One", "Unit Two"}),
            (dict(reference, heading_chain=[{"title": "Shared interface", "number": "2", "page": 3}]), catalogue),
            (dict(reference, mapped_target_references=[], paragraph_context_nodes=[]), catalogue),
        ):
            aliases = {"Unit One": ["Shared interface"], "Unit Two": ["Shared interface"]}
            self.assertEqual(
                pilot._scope_from_rag_reference(modified, choices, {}, aliases)["status"], "unresolved",
            )

    def test_first_draft_fills_broad_review_hierarchy_from_cached_source_without_owner(self):
        from retrieval.source_evidence import cache_pdf_source

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "2. Product context")
            page.insert_text((40, 100), "Figure 1: Example diagram")
            page.insert_text((40, 140), "The System coordinates Unit One and Unit Two.")
            document.save(self.source.path)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", self.source.path, self.source.relative_path,
        )
        row = self.candidate("1", source_ids="")
        row["source_sha256"] = cached["sha256"]
        pilot._write_review_sheet(self.book, [row])
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            result = pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["requirement_scope_node"], "System")
        self.assertEqual(saved["figure_scope_level"], "system")
        self.assertEqual(saved["candidate_statement"], row["candidate_statement"])
        self.assertEqual(saved["mapping_review_decision"], "pending_review")
        self.assertEqual(saved["translation_review_decision"], "pending_review")
        self.assertEqual(result["unresolved"], [])

    def test_containing_requirement_precedes_broad_heading_and_other_section_actors(self):
        reference = {
            "source_revision_check": "SHA-256 matches cached revision", "source_file": "source.pdf", "page": 3,
            "status": "source_reference_found", "heading_chain": [{"number": "2", "title": "Digital overview", "page": 2}],
            "containing_records": [{"id": "REQ_001"}],
            "mapped_target_references": [
                {"node": "Unit One", "supporting_source_ids": ["REQ_001"]},
                {"node": "Unit Two", "supporting_source_ids": ["REQ_002"]},
            ],
        }
        proposal = pilot._scope_from_rag_reference(reference, {"System", "Digital", "Unit One", "Unit Two"}, {}, {})
        self.assertEqual(proposal["node"], "Unit One")
        self.assertIn("enclosing this image", proposal["basis"])

    def test_generic_paragraph_uses_reviewed_description_and_exact_context_not_caption_guess(self):
        reference = {
            "source_revision_check": "SHA-256 matches cached revision", "source_file": "source.pdf", "page": 3,
            "status": "source_reference_found", "heading_chain": [{"number": "2", "title": "Operation", "page": 2}],
            "paragraph_context_nodes": ["Unit Two"], "mapped_target_references": [],
        }
        choices = {"System", "Digital", "Unit One", "Unit Two"}
        self.assertEqual(pilot._scope_from_rag_reference(reference, choices, {}, {})["node"], "Unit Two")
        reference["reviewed_description_references"] = [{"node": "Unit One", "record_id": "description-one"}]
        proposal = pilot._scope_from_rag_reference(reference, choices, {}, {})
        self.assertEqual(proposal["node"], "Unit One")
        self.assertIn("description-one", proposal["basis"])

    def test_description_scope_is_bound_to_exact_section_spans_and_human_edits_are_preserved(self):
        from retrieval.source_evidence import cache_pdf_source

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "2. Product context")
            page.insert_text((40, 100), "The System coordinates Unit One and Unit Two.")
            page.insert_text((40, 140), "Figure 1: Example diagram")
            page.insert_text((40, 180), "3. Other context")
            page.insert_text((40, 220), "Unrelated descriptive evidence.")
            document.save(self.source.path)
        database = self.root / "artifacts" / "rag" / "rag_index.sqlite"
        cached = cache_pdf_source(database, self.source.path, self.source.relative_path)
        from retrieval.source_context import retrieve_source_context
        text = retrieve_source_context(
            self.root, self.source.relative_path, source_sha256=cached["sha256"],
        )["page_texts"][0]
        row = dict(self.candidate("1", source_ids=""), source_sha256=cached["sha256"])
        pilot._write_review_sheet(self.book, [row])
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(pilot._read_review_rows(self.book)[0]["requirement_scope_node"], "System")
        workbook = load_workbook(self.book)
        sheet = workbook.create_sheet("Descriptive Content Review")
        sheet.append(["record_id", "review_decision", "mapped_block", "domain", "source_file",
                      "source_revision_id", "source_spans_json"])
        sheet.append(["context-one", "approved", "Unit One", "digital", "source.pdf", "revision",
                      '[{"page":1,"start":0,"end":10}]'])
        sheet.append(["unrelated", "approved", "Unit Two", "digital", "source.pdf", "revision",
                      json.dumps([{"page": 1, "start": text.index("3. Other context"), "end": len(text)}])])
        workbook.save(self.book)
        workbook.close()
        with patch("pymupdf.open", side_effect=AssertionError("RAG only")):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["requirement_scope_node"], "Unit One")
        self.assertEqual(saved["reuse_documents"], "IPOS")
        self.assertIn("context-one", saved["mapping_rationale"])
        workbook = load_workbook(self.book)
        sheet = workbook[pilot.FIGURE_SHEET]
        sheet.cell(2, pilot.REVIEW_FIELDS.index("requirement_scope_node") + 1).value = "Unit Two"
        workbook.save(self.book)
        workbook.close()
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(pilot._read_review_rows(self.book)[0]["requirement_scope_node"], "Unit Two")

    def test_reference_lookup_keeps_same_filename_revisions_separate(self):
        first = self.candidate("1", source_ids="")
        second = dict(self.candidate("2", source_ids=""), source_sha256="b" * 64)
        pilot._write_review_sheet(self.book, [first, second])

        def context_for_revision(_root, _source, *, database_path, source_sha256):
            node = "Unit One" if source_sha256 == first["source_sha256"] else "Unit Two"
            return {
                "status": "INDEXED", "database": str(database_path), "chunks": [],
                "source_revision_check": "SHA-256 matches the requested immutable cached source revision.",
                "page_texts": [f"5.1. {node} integration\nFigure 1: Example diagram"],
            }

        with patch("retrieval.source_context.retrieve_source_context", side_effect=context_for_revision) as query:
            references = pilot.collect_figure_mapping_references(self.root, self.book, [first, second])
        self.assertEqual(query.call_count, 2)
        self.assertEqual([r["scope_proposal"]["node"] for r in references], ["Unit One", "Unit Two"])

    def test_pending_classification_uses_reviewed_source_domain_not_requirement_level(self):
        from retrieval.source_evidence import cache_pdf_source

        with pymupdf.open() as document:
            page = document.new_page()
            page.insert_text((40, 60), "5.1. Unit One integration")
            page.insert_text((40, 100), "Figure 1: Example diagram")
            page = document.new_page()
            page.insert_text((40, 60), "Additional source description.")
            document.save(self.source.path)
        cached = cache_pdf_source(
            self.root / "artifacts" / "rag" / "rag_index.sqlite", self.source.path, self.source.relative_path,
        )
        row = self.candidate("1")
        row.update(source_sha256=cached["sha256"], figure_scope_node="Unit One", requirement_scope_node="Unit One")
        connection = sqlite3.connect(self.database)
        connection.execute("UPDATE canonical_requirement_revisions SET approved_classification='System'")
        connection.commit()
        connection.close()
        workbook = load_workbook(self.book)
        sheet = workbook.create_sheet("Descriptive Content Review")
        sheet.append(["record_id", "review_decision", "mapped_block", "domain", "source_file",
                      "source_revision_id", "source_spans_json"])
        sheet.append(["context-one", "approved", "Unit One", "digital", "source.pdf", "revision", '[{"page":2}]'])
        workbook.save(self.book)
        workbook.close()
        pilot._write_review_sheet(self.book, [row])
        pilot.compile_first_figure_draft(self.root, self.book, "alex")
        saved = pilot._read_review_rows(self.book)[0]
        self.assertEqual(saved["approved_classification"], "Digital")
        self.assertEqual(saved["requirement_scope_node"], "Unit One")
        self.assertEqual(saved["mapping_review_decision"], "pending_review")
        self.assertIn("DRAFT REVIEW:", saved["mapping_reference"])

    def test_stale_impacted_and_conflicting_database_evidence_remains_unresolved(self):
        fresh = self.candidate("1")
        old_revision = dict(fresh, source_revision_id="other-revision")
        pilot._propose_review_mappings(self.root, self.book, [old_revision])
        self.assertEqual(old_revision["requirement_scope_node"], "")
        connection = sqlite3.connect(self.database)
        connection.execute("UPDATE architecture_mappings SET lifecycle_state='impacted'")
        connection.commit()
        connection.close()
        impacted = copy.deepcopy(fresh)
        pilot._propose_review_mappings(self.root, self.book, [impacted])
        self.assertEqual(impacted["requirement_scope_node"], "")
        connection = sqlite3.connect(self.database)
        connection.execute("UPDATE architecture_mappings SET lifecycle_state='approved'")
        connection.execute("INSERT INTO architecture_mappings VALUES ('map-two','Example','can-one','Unit Two','approved')")
        connection.commit()
        connection.close()
        conflicting = copy.deepcopy(fresh)
        pilot._propose_review_mappings(self.root, self.book, [conflicting])
        self.assertEqual(conflicting["requirement_scope_node"], "")

    def test_refuses_missing_identity_open_workbook_and_official_target(self):
        pilot._write_review_sheet(self.book, [self.candidate("1")])
        with self.assertRaisesRegex(ValueError, "user ID"):
            pilot.compile_first_figure_draft(self.root, self.book, " ")
        lock = self.book.with_name("~$" + self.book.name)
        lock.touch()
        original = self.book.read_bytes()
        with self.assertRaisesRegex(ValueError, "close"):
            pilot.compile_first_figure_draft(self.root, self.book, "alex")
        self.assertEqual(self.book.read_bytes(), original)
        with self.assertRaisesRegex(ValueError, "isolated"):
            pilot.compile_first_figure_draft(self.root, self.root / "artifacts" / "stage1_specs" / "official.xlsx", "alex")

    def test_gui_draft_button_uses_explicit_identity_and_selected_workbook(self):
        from workflow_gui import WorkflowGUI

        gui = object.__new__(WorkflowGUI)
        gui.root = Mock()
        gui.is_running = False
        gui.append_log = Mock()
        result = {"prepared_by": "alex", "updated_rows": 2, "preserved_reviewed_rows": 1, "unresolved": []}
        with patch("workflow_gui.simpledialog.askstring", return_value="alex"), \
                patch("graphical_evidence_pilot.compile_first_figure_draft", return_value=result) as compile_draft, \
                patch("workflow_gui.messagebox.showinfo") as show:
            gui._compile_first_figure_draft(self.book)
        compile_draft.assert_called_once()
        self.assertEqual(compile_draft.call_args.args[1:], (self.book, "alex"))
        show.assert_called_once()
        with patch("workflow_gui.simpledialog.askstring", return_value=None), \
                patch("graphical_evidence_pilot.compile_first_figure_draft") as compile_draft:
            gui._compile_first_figure_draft(self.book)
        compile_draft.assert_not_called()


if __name__ == "__main__":
    unittest.main()
