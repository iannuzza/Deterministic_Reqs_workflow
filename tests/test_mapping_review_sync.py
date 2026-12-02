import csv
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from openpyxl import Workbook, load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from mapping_review_sync import (
    _descriptive_review_error, _row_is_valid, ensure_mapping_review_pair_synced, mapping_review_pair_is_synced,
    sync_mapping_workbook_to_csv,
)
import workflow_cli
from mapping_review_sync import (
    ARCHITECTURE_SHEET, DESTINATIONS_SHEET, DESCRIPTIVE_SHEET,
    reviewed_descriptive_context, write_descriptive_review_sheet,
)
from generate_stage2_specs import _write_mapping_workbook


FIELDS = ["requirement_id", "approved_classification", "review_decision", "approved_block", "reviewer_notes", "allocation_class", "owning_target", "allocation_rationale", "lineage_mode"]


class MappingReviewSyncTests(unittest.TestCase):
    def test_initial_workbook_round_trips_without_descriptive_records(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.xlsx"
            workbook = Workbook()
            workbook.save(path)
            workbook.close()
            draft = {"block_defs": {"Controller": {}},
                     "governed_source_context": {"version": 1, "records": []}}
            write_descriptive_review_sheet(path, draft)
            self.assertEqual(reviewed_descriptive_context(path, draft, draft)["records"], [])

    def test_descriptive_source_gate_errors_are_readable_and_located(self):
        message = _descriptive_review_error(
            [
                "descriptive_source_context_not_complete:D1",
                "governed_source_context_unverified_origin_requires_review:D2",
            ],
            ["record_id", "review_decision"],
            {"D1": 2, "D2": 3},
            [
                {
                    "record_id": "D1",
                    "gap": "Source quote is present, but the complete native paragraph is not established.",
                },
                {"record_id": "D2", "gap": "Source revision could not be verified."},
            ],
        )

        self.assertIn("Descriptive Content Review!B2 (review_decision)", message)
        self.assertIn("Descriptive Content Review!B3 (review_decision)", message)
        self.assertIn("complete native paragraph is not established", message)
        self.assertIn("Source revision could not be verified", message)
        self.assertIn("otherwise reject this candidate", message)
        self.assertNotIn("descriptive_source_context_not_complete", message)
        self.assertNotIn("governed_source_context_unverified_origin_requires_review", message)

    def test_workbook_refresh_guard_protects_approved_rows_across_sheets(self):
        from mapping_review_sync import _assert_approved_review_rows_unchanged

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            before = root / "before.xlsx"
            workbook = Workbook()
            architecture = workbook.active
            architecture.title = "Architecture Mapping Review"
            architecture.append(["requirement_id", "review_decision", "approved_block"])
            architecture.append(["R1", "approved", "Controller"])
            architecture.append(["R2", "pending", ""])
            descriptive = workbook.create_sheet("Descriptive Content Review")
            descriptive.append(["record_id", "review_decision", "review_rationale"])
            descriptive.append(["D1", "approved", "Reviewed"])
            figure = workbook.create_sheet("Figure Requirements Review")
            figure.append(["candidate_id", "translation_review_decision", "mapping_review_decision"])
            figure.append(["F1", "approved", "approved"])
            workbook.save(before)
            workbook.close()

            pending_edit = root / "pending_edit.xlsx"
            pending_edit.write_bytes(before.read_bytes())
            workbook = load_workbook(pending_edit)
            workbook["Architecture Mapping Review"]["C3"] = "New pending value"
            workbook.save(pending_edit)
            workbook.close()
            _assert_approved_review_rows_unchanged(before, pending_edit)

            for sheet_name, address in (
                ("Architecture Mapping Review", "B2"),
                ("Descriptive Content Review", "B2"),
                ("Figure Requirements Review", "B2"),
            ):
                with self.subTest(sheet=sheet_name):
                    changed = root / "changed.xlsx"
                    changed.write_bytes(before.read_bytes())
                    workbook = load_workbook(changed)
                    workbook[sheet_name][address] = "pending"
                    workbook.save(changed)
                    workbook.close()
                    with self.assertRaisesRegex(ValueError, sheet_name):
                        _assert_approved_review_rows_unchanged(before, changed)

    def test_dropdown_refresh_repairs_frozen_active_cell_pane_without_changing_layout(self):
        from xml.etree import ElementTree
        from mapping_review_sync import _update_descriptive_dropdowns

        xml = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
               '<sheetViews><sheetView workbookViewId="0" zoomScale="85">'
               '<pane xSplit="4" ySplit="1" topLeftCell="V22" activePane="bottomRight" state="frozen"/>'
               '<selection pane="topRight"/><selection pane="bottomLeft"/>'
               '<selection pane="bottomRight" activeCell="C22" sqref="C22"/>'
               '</sheetView></sheetViews><sheetData/></worksheet>')
        updated = _update_descriptive_dropdowns(xml, ["review_decision", "mapped_block", "domain"], 162)
        namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        view = ElementTree.fromstring(updated).find(namespace + "sheetViews")[0]
        pane = view.find(namespace + "pane")
        self.assertEqual(pane.get("activePane"), "bottomLeft")
        self.assertEqual(pane.get("topLeftCell"), "V22")
        self.assertEqual((pane.get("xSplit"), pane.get("ySplit"), view.get("zoomScale")), ("4", "1", "85"))
        selections = view.findall(namespace + "selection")
        active = next(selection for selection in selections if selection.get("activeCell") == "C22")
        self.assertEqual(active.get("pane"), "bottomLeft")
        self.assertEqual(active.get("sqref"), "C22")
        self.assertEqual(sum(selection.get("pane") == "bottomLeft" for selection in selections), 1)
        self.assertEqual(_update_descriptive_dropdowns(updated, ["review_decision", "mapped_block", "domain"], 162), updated)

    def test_descriptive_dropdown_only_refresh_preserves_colors_styles_and_other_members(self):
        import re
        import zipfile
        from mapping_review_sync import refresh_workbook_review_colors

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.xlsx"
            workbook = Workbook()
            worksheet = workbook.active
            worksheet.title = DESCRIPTIVE_SHEET
            worksheet.append(["review_decision", "mapped_block", "domain", "classification"])
            worksheet.append(["approved", "Controller", "digital", "shared"])
            workbook.save(path)
            workbook.close()
            with zipfile.ZipFile(path) as archive:
                before = {name: archive.read(name) for name in archive.namelist()}
            self.assertTrue(refresh_workbook_review_colors(path, backup_path=Path(directory) / "before.xlsx",
                                                          dropdowns_only=True))
            with zipfile.ZipFile(path) as archive:
                for name, content in before.items():
                    if name == "xl/worksheets/sheet1.xml":
                        self.assertEqual(re.sub(rb"<dataValidations\b[^>]*>.*?</dataValidations>", b"",
                                                archive.read(name), flags=re.S), content)
                    else:
                        self.assertEqual(archive.read(name), content, name)
            installed = path.read_bytes()
            self.assertFalse(refresh_workbook_review_colors(path, backup_path=Path(directory) / "unused.xlsx",
                                                           dropdowns_only=True))
            self.assertEqual(path.read_bytes(), installed)

    def test_descriptive_dropdowns_are_visible_complete_and_preserve_other_native_xml(self):
        from xml.etree import ElementTree
        from mapping_review_sync import _update_descriptive_dropdowns

        headers = ["review_decision", "mapped_block", "domain", "classification"]
        extension = '<extLst><ext uri="retained"><payload xmlns="urn:retained">unchanged</payload></ext></extLst>'
        xml = ('<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:xr="http://schemas.microsoft.com/office/spreadsheetml/2014/revision">'
               '<sheetData/><dataValidations count="2">'
               '<dataValidation type="list" showDropDown="1" sqref="C2:C4" xr:uid="keep-id">'
               '<formula1>"digital,analog,mixed_signal,system"</formula1></dataValidation>'
               '<dataValidation type="list" sqref="B2:B8"><formula1>"Controller"</formula1></dataValidation>'
               '</dataValidations><pageMargins/>' + extension + '</worksheet>')
        updated = _update_descriptive_dropdowns(xml, headers, 8)
        namespace = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
        validations = ElementTree.fromstring(updated).find(namespace + "dataValidations")
        domain = next(rule for rule in validations if rule.get("sqref") == "C2:C8")
        self.assertEqual(domain.get("showDropDown"), "0")
        self.assertEqual(domain.get("showErrorMessage"), "1")
        self.assertEqual(domain.find(namespace + "formula1").text, '"digital,analog,mixed_signal,system"')
        self.assertEqual(domain.get("{http://schemas.microsoft.com/office/spreadsheetml/2014/revision}uid"), "keep-id")
        self.assertIn(extension, updated)
        self.assertIn('<dataValidation type="list" sqref="B2:B8"><formula1>"Controller"</formula1></dataValidation>', updated)
        self.assertEqual(_update_descriptive_dropdowns(updated, headers, 8), updated)
        reordered = _update_descriptive_dropdowns(
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData/></worksheet>',
            ["statement", "domain"], 3,
        )
        self.assertIn('sqref="B2:B3"', reordered)

    def test_architecture_dynamic_colors_allow_reviewed_top_digital_without_fabricated_owner(self):
        from mapping_review_sync import architecture_review_approved_formula

        formula = architecture_review_approved_formula(FIELDS)
        self.assertIn('OR($D2<>"",AND($F2="top_digital_architecture",$B2="Digital"))', formula)
        self.assertIn('OR($C2="approved",$C2="reassigned")', formula)
        self.assertIn('AND($F2="top_digital_architecture",$G2="DRS")', formula)
        self.assertIn('LEFT($H2,16)<>"REVIEW_REQUIRED:"', formula)

    def test_dynamic_review_colors_preserve_cells_custom_rules_and_are_idempotent(self):
        from openpyxl.formatting.rule import FormulaRule
        from openpyxl.styles import PatternFill
        from mapping_review_sync import refresh_workbook_review_colors, DESTINATIONS_SHEET
        from descriptive_review_proposals import PROPOSAL_FIELDS

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.xlsx"
            workbook = Workbook()
            source = workbook.active
            source.title = DESCRIPTIVE_SHEET
            source.append(["review_decision", "mapped_block", "domain", "classification",
                           "record_id", "origin_status", "statement"])
            statement = "The controller operates."
            source.append(["approved", "Controller", "digital", "shared", "description-1",
                           "UNVERIFIED", statement])
            architecture = workbook.create_sheet(ARCHITECTURE_SHEET)
            architecture.append(["review_decision"])
            architecture.append(["approved"])
            choices = workbook.create_sheet("Approved Block Choices")
            choices.append(["approved_block choices"])
            choices.append(["Controller"])
            audit = workbook.create_sheet("Descriptive Source Audit")
            audit.append(["review_row", "record_id", "review_decision", "section",
                          "source_file", "context_status"])
            audit.append(["2", "description-1", "approved", "1", "source.pdf", "complete_native_context"])
            destination = workbook.create_sheet(DESTINATIONS_SHEET)
            destination.append(PROPOSAL_FIELDS)
            row = {"record_id": "description-1", "use_id": "destination-1", "document": "DRS",
                   "block": "Controller", "domain": "digital", "role": "functions", "excerpt": statement,
                   "start": "0", "end": str(len(statement)), "rationale": "Reviewed destination.",
                   "supporting_record_ids": "[]", "review_decision": "approved",
                   "support_status": "ready", "proposal_fingerprint": "working:bound"}
            destination.append([row.get(field, "") for field in PROPOSAL_FIELDS])
            destination.append([dict(row, use_id="destination-2", review_decision="pending",
                                     support_status="projection_gap").get(field, "") for field in PROPOSAL_FIELDS])
            custom = FormulaRule(formula=['$A2="rejected"'], fill=PatternFill("solid", fgColor="FF0000FF"))
            source.conditional_formatting.add("G2:G2", custom)
            workbook.save(path)
            workbook.close()
            before = load_workbook(path)
            values = {sheet.title: list(sheet.values) for sheet in before}
            before.close()

            self.assertTrue(refresh_workbook_review_colors(path, backup_path=Path(directory) / "before.xlsx"))
            after = load_workbook(path)
            try:
                self.assertEqual({sheet.title: list(sheet.values) for sheet in after}, values)
                self.assertEqual(after.calculation.calcMode, "auto")
                for field in ("review_decision", "rationale"):
                    column = "L" if field == "review_decision" else "J"
                    rules = after[DESTINATIONS_SHEET].conditional_formatting[f"{column}2:{column}3"]
                    self.assertEqual(len(rules), 2)
                    self.assertEqual(rules[0].dxf.fill.fgColor.rgb, "FFC6EFCE")
                    self.assertEqual(rules[1].dxf.fill.fgColor.rgb, "FFFFF2CC")
                    self.assertIn('EXACT($L2,"approved")', rules[0].formula[0])
                    self.assertIn('EXACT($N2,"ready")', rules[0].formula[0])
                    self.assertNotIn('LEN(TRIM($J2))>0', rules[0].formula[0])
                    self.assertNotIn('$O2<>""', rules[0].formula[0])
                    self.assertNotIn("INDIRECT(", rules[0].formula[0])
                    self.assertNotIn("Descriptive Content Review", rules[0].formula[0])
                    self.assertNotIn("Descriptive Source Audit", rules[0].formula[0])
                    self.assertNotIn("Approved Block Choices", rules[0].formula[0])
                    self.assertIn('COUNTIFS($A$2:$A$3,$A2,$B$2:$B$3,$B2)=1', rules[0].formula[0])
                    self.assertIn('LEN($G2)=VALUE($I2)-VALUE($H2)', rules[0].formula[0])
                self.assertFalse(any(name.startswith("ReviewColor_") for name in after.defined_names))
                for sheet_name in (ARCHITECTURE_SHEET, DESCRIPTIVE_SHEET, DESTINATIONS_SHEET):
                    self.assertFalse(any(
                        "INDIRECT(" in formula or "!" in formula
                        for rules in after[sheet_name].conditional_formatting._cf_rules.values()
                        for rule in rules
                        for formula in (rule.formula or [])
                    ))
                descriptive_formulas = [
                    formula for rules in after[DESCRIPTIVE_SHEET].conditional_formatting._cf_rules.values()
                    for rule in rules for formula in (rule.formula or [])
                    if "descriptive-source-colors-v1" in formula
                ]
                self.assertTrue(any('EXACT($A2,"approved")' in formula for formula in descriptive_formulas))
                self.assertFalse(any("origin_status" in formula for formula in descriptive_formulas))
                self.assertEqual(after[DESCRIPTIVE_SHEET].conditional_formatting["G2:G2"][0].formula, custom.formula)
            finally:
                after.close()
            installed = path.read_bytes()
            self.assertFalse(refresh_workbook_review_colors(path, backup_path=Path(directory) / "unused.xlsx"))
            self.assertEqual(path.read_bytes(), installed)

    def test_dynamic_colors_preserve_native_extensions_and_refuse_open_workbook(self):
        import zipfile
        from mapping_review_sync import refresh_workbook_review_colors

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.xlsx"
            self._write_workbook(path, [{field: "" for field in FIELDS}])
            with zipfile.ZipFile(path) as archive:
                contents = {name: archive.read(name) for name in archive.namelist()}
            extension = '<extLst><ext uri="retained-native-extension"><payload xmlns="urn:retained">unchanged</payload></ext></extLst>'
            contents["xl/worksheets/sheet1.xml"] = contents["xl/worksheets/sheet1.xml"].replace(
                b"</worksheet>", extension.encode() + b"</worksheet>")
            with zipfile.ZipFile(path, "w") as archive:
                for name, content in contents.items():
                    archive.writestr(name, content)
            original = path.read_bytes()
            lock = path.with_name("~$" + path.name)
            lock.write_text("open", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "close Excel"):
                refresh_workbook_review_colors(path, backup_path=Path(directory) / "before.xlsx")
            self.assertEqual(path.read_bytes(), original)
            lock.unlink()
            self.assertTrue(refresh_workbook_review_colors(path, backup_path=Path(directory) / "before.xlsx"))
            with zipfile.ZipFile(path) as archive:
                self.assertIn(extension.encode(), archive.read("xl/worksheets/sheet1.xml"))
                for name, content in contents.items():
                    if name not in {"xl/worksheets/sheet1.xml", "xl/styles.xml", "xl/workbook.xml"}:
                        self.assertEqual(archive.read(name), content, name)
            installed = path.read_bytes()
            self.assertFalse(refresh_workbook_review_colors(path, backup_path=Path(directory) / "unused.xlsx"))
            self.assertEqual(path.read_bytes(), installed)

    def test_descriptive_admission_preserves_candidate_and_requires_explicit_review(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "review.xlsx"
            workbook = Workbook()
            workbook.save(path)
            workbook.close()
            statement = "The controller identifies the working state."
            record = {
                "record_id": "description-1", "statement": statement,
                "content_sha256": hashlib.sha256(statement.encode()).hexdigest(),
                "evidence_kind": "descriptive", "source_file": "source.pdf",
                "source_revision_id": "revision-1",
                "source_spans_json": json.dumps([{"page": 2, "line": 3, "text_file": "page.txt", "artifact_sha256": "a" * 64}]),
                "review_decision": "pending", "mapped_block": "Controller",
                "domain": "digital", "review_rationale": "",
                "required_for_review": True,
            }
            draft = {"governed_source_context": {"version": 1, "records": [record]}}
            profile = {"block_defs": {"Controller": {}}}
            write_descriptive_review_sheet(path, draft)
            result = reviewed_descriptive_context(path, draft, profile)
            self.assertEqual(result["records"][0], record)
            workbook = load_workbook(path)
            sheet = workbook[DESCRIPTIVE_SHEET]
            sheet.cell(2, 1).value = "approved"
            workbook.save(path)
            workbook.close()
            with self.assertRaisesRegex(ValueError, "missing_review_rationale"):
                reviewed_descriptive_context(path, draft, profile)
            workbook = load_workbook(path)
            workbook[DESCRIPTIVE_SHEET].cell(2, 4).value = "Explicitly reviewed source content."
            workbook.save(path)
            workbook.close()
            result = reviewed_descriptive_context(path, draft, profile)
            self.assertEqual(result["records"][0]["review_decision"], "approved")
            self.assertEqual(result["records"][0]["statement"], statement)
            from validate_stage2_profile import validate_approval_evidence, _draft_review_sha256
            from freeze_stage2b_snapshot import _register_approved_profiles
            from canonical_store import connect
            root = Path(directory)
            (root / "config").mkdir()
            mapping = root / "review.csv"
            mapping.write_text("requirement_id\nREQ-1\n", encoding="utf-8")
            draft_path = root / "draft.json"
            draft_path.write_text(json.dumps(draft), encoding="utf-8")
            profile["governed_source_context"] = result
            profile["approval"] = {
                "status": "approved", "approved_by": "test reviewer",
                "reviewed_draft_profile_sha256": _draft_review_sha256(draft),
                "reviewed_mapping_preview_csv_sha256": hashlib.sha256(mapping.read_bytes()).hexdigest(),
            }
            profile_path = root / "config/stage2_mirco_arc_profile.json"
            profile_path.write_text(json.dumps(profile), encoding="utf-8")
            self.assertEqual(validate_approval_evidence(profile_path, draft_path, mapping), [])
            for name in ("domain_vocabulary.json", "ontology_role_taxonomy.json"):
                (root / "config" / name).write_text("{}", encoding="utf-8")
            connection = connect(root)
            try:
                connection.execute("INSERT INTO projects(project_id,project_name,created_at) VALUES (?,?,?)",
                                   ("test-project", "Test Project", "2026-01-01"))
                connection.commit()
            finally:
                connection.close()
            _register_approved_profiles(root, "test-project", "test reviewer")
            connection = connect(root)
            try:
                saved = connection.execute("SELECT profile_payload_json FROM profile_revisions WHERE profile_kind='architecture'").fetchone()
                self.assertEqual(json.loads(saved[0])["governed_source_context"], result)
                self.assertEqual(connection.execute("SELECT COUNT(*) FROM snapshots").fetchone()[0], 0)
            finally:
                connection.close()
            workbook = load_workbook(path)
            sheet = workbook[DESCRIPTIVE_SHEET]
            headers = [cell.value for cell in sheet[1]]
            sheet.cell(2, headers.index("statement") + 1).value = "Changed meaning."
            workbook.save(path)
            workbook.close()
            with self.assertRaisesRegex(ValueError, "text/provenance was changed"):
                reviewed_descriptive_context(path, draft, profile)

    def _write_csv(self, path, rows):
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows(rows)

    def _write_workbook(self, path, rows):
        workbook = Workbook()
        sheet = workbook.active
        sheet.title = "Architecture Mapping Review"
        sheet.append(FIELDS)
        for row in rows:
            sheet.append([row.get(field, "") for field in FIELDS])
        workbook.create_sheet("Approved Block Choices")
        workbook.save(path)
        workbook.close()

    def test_row_validity_predicate_matches_complete_and_incomplete_review_rows(self):
        complete = {
            "approved_classification": "Digital",
            "approved_block": "Controller",
            "allocation_class": "block_local_digital",
            "owning_target": "Digital IPOS",
            "allocation_rationale": "Supported by reviewed architecture evidence.",
            "lineage_mode": "normal_hierarchical",
            "source_origin_req_ids": "REQ-1",
            "hierarchy_parent_req_ids": "SRS-REQ-001",
        }
        self.assertTrue(_row_is_valid(complete))
        self.assertFalse(_row_is_valid(dict(complete, owning_target="Analog IPOS")))

    def test_top_digital_mapping_can_be_valid_without_invented_block(self):
        self.assertTrue(_row_is_valid({
            "approved_classification": "Digital",
            "approved_block": "",
            "allocation_class": "top_digital_architecture",
            "owning_target": "DRS",
            "allocation_rationale": "Top-level source contract.",
            "lineage_mode": "normal_hierarchical",
            "source_origin_req_ids": "MAP_REQ_01",
        }))

    def test_sync_preserves_new_immutable_metadata_when_workbook_has_old_headers(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            row = {
                "requirement_id": "MAP_REQ_01",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "",
                "reviewer_notes": "",
                "allocation_class": "top_digital_architecture",
                "owning_target": "DRS",
                "allocation_rationale": "Top-level source contract.",
                "lineage_mode": "normal_hierarchical",
                "source_table_metadata_json": "{\"kind\":\"top_level_interconnect_memory_map\"}",
            }
            with csv_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=FIELDS + ["source_table_metadata_json"])
                writer.writeheader()
                writer.writerow(row)
            self._write_workbook(workbook_path, [row])
            workbook = load_workbook(workbook_path)
            choices = workbook.create_sheet("Approved Block Choices")
            choices.append(["approved_block choices"])
            choices.append(["Unassigned"])
            choices.sheet_state = "hidden"
            workbook.save(workbook_path)
            workbook.close()
            self.assertEqual(sync_mapping_workbook_to_csv(workbook_path, csv_path), 1)
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                synchronized = next(csv.DictReader(handle))
        self.assertEqual(synchronized["source_table_metadata_json"], row["source_table_metadata_json"])
        self.assertEqual(synchronized["review_decision"], "pending_review")

    def test_saved_assignments_preserve_workbook_blanks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [
                {"requirement_id": "REQ-1", "approved_classification": "Digital", "review_decision": "pending_review", "approved_block": "", "reviewer_notes": "", "allocation_class": "block_local_digital", "owning_target": "Digital IPOS", "allocation_rationale": "prefilled", "lineage_mode": "normal_hierarchical"},
                {"requirement_id": "REQ-2", "approved_classification": "Analog", "review_decision": "pending_review", "approved_block": "", "reviewer_notes": "", "allocation_class": "", "owning_target": "", "allocation_rationale": "", "lineage_mode": ""},
            ]
            self._write_csv(csv_path, baseline)
            saved = [dict(baseline[0], approved_block="Controller", allocation_class="", owning_target="", allocation_rationale="", lineage_mode=""), dict(baseline[1], approved_block="ADC")]
            self._write_workbook(workbook_path, saved)
            self.assertEqual(sync_mapping_workbook_to_csv(workbook_path, csv_path), 2)
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual([(row["approved_block"], row["review_decision"]) for row in rows], [("Controller", "pending_review"), ("ADC", "pending_review")])
            self.assertEqual(rows[0]["allocation_class"], "")

    def test_missing_workbook_id_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [
                {"requirement_id": "REQ-1", "approved_classification": "Digital", "review_decision": "pending_review", "approved_block": "", "reviewer_notes": ""},
                {"requirement_id": "REQ-2", "approved_classification": "Analog", "review_decision": "pending_review", "approved_block": "", "reviewer_notes": ""},
            ]
            self._write_csv(csv_path, baseline)
            self._write_workbook(workbook_path, [baseline[0]])
            with self.assertRaisesRegex(ValueError, "missing requirement IDs: REQ-2"):
                sync_mapping_workbook_to_csv(workbook_path, csv_path)

    def test_workbook_decision_is_authoritative(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "",
                "reviewer_notes": "",
            }]
            self._write_csv(csv_path, baseline)
            saved = [dict(baseline[0], review_decision="approved", approved_block="Controller")]
            self._write_workbook(workbook_path, saved)
            sync_mapping_workbook_to_csv(workbook_path, csv_path)
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["review_decision"], "approved")
            self.assertEqual(row["approved_block"], "Controller")

    def test_xlsx_csv_xlsx_roundtrip_preserves_reviewed_value(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "Controller",
                "reviewer_notes": "",
            }]
            self._write_csv(csv_path, baseline)
            _write_mapping_workbook(csv_path)

            workbook = load_workbook(workbook_path)
            try:
                sheet = workbook["Architecture Mapping Review"]
                decision_column = FIELDS.index("review_decision") + 1
                sheet.cell(row=2, column=decision_column).value = "approved"
                workbook.save(workbook_path)
            finally:
                workbook.close()

            sync_mapping_workbook_to_csv(workbook_path, csv_path)
            regenerated_path = _write_mapping_workbook(csv_path)
            regenerated = load_workbook(regenerated_path, data_only=False)
            try:
                decision_cell = regenerated["Architecture Mapping Review"].cell(
                    row=2,
                    column=decision_column,
                )
                self.assertEqual(decision_cell.value, "approved")
            finally:
                regenerated.close()

    def test_accepted_decision_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "Controller",
                "reviewer_notes": "",
            }]
            self._write_csv(csv_path, baseline)
            self._write_workbook(workbook_path, [dict(baseline[0], review_decision="accepted")])
            with self.assertRaisesRegex(ValueError, "Unsupported review_decision"):
                sync_mapping_workbook_to_csv(workbook_path, csv_path)

    def test_valid_workbook_edits_do_not_auto_approve_pending_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            baseline = [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "Supported by the reviewed architecture evidence.",
                "lineage_mode": "normal_hierarchical",
            }]
            self._write_csv(csv_path, baseline)
            self._write_workbook(workbook_path, [dict(baseline[0], approved_block="Controller")])
            workbook = load_workbook(workbook_path)
            workbook[ARCHITECTURE_SHEET]["C2"] = "pending_review"
            workbook.save(workbook_path)
            workbook.close()
            sync_mapping_workbook_to_csv(workbook_path, csv_path)
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["review_decision"], "pending_review")

    def test_blank_decision_reports_exact_workbook_cell(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            workbook_path = root / "architecture_mapping_preview.xlsx"
            row = {
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "Controller",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "Supported by reviewed evidence.",
                "lineage_mode": "normal_hierarchical",
            }
            self._write_csv(csv_path, [row])
            self._write_workbook(workbook_path, [dict(row, review_decision="")])
            with self.assertRaisesRegex(ValueError, r"Architecture Mapping Review!C2"):
                sync_mapping_workbook_to_csv(workbook_path, csv_path)

    def test_preflight_syncs_workbook_edits_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage1_specs = root / "artifacts" / "stage1_specs"
            stage1_specs.mkdir(parents=True)
            csv_path = stage1_specs / "architecture_mapping_preview.csv"
            workbook_path = stage1_specs / "architecture_mapping_preview.xlsx"
            baseline = [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "Supported by reviewed evidence.",
                "lineage_mode": "normal_hierarchical",
            }]
            self._write_csv(csv_path, baseline)
            self._write_workbook(workbook_path, baseline)
            self.assertTrue(mapping_review_pair_is_synced(workbook_path, csv_path))

            workbook = load_workbook(workbook_path)
            workbook[ARCHITECTURE_SHEET]["D2"] = "Controller"
            workbook.save(workbook_path)
            workbook.close()

            result = ensure_mapping_review_pair_synced(root)
            self.assertEqual(result["status"], "synced")
            with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                row = next(csv.DictReader(handle))
            self.assertEqual(row["approved_block"], "Controller")
            self.assertEqual(row["review_decision"], "pending_review")
            self.assertTrue(mapping_review_pair_is_synced(workbook_path, csv_path))
            self.assertEqual(ensure_mapping_review_pair_synced(root)["status"], "already_synced")

    def test_cli_runner_synchronizes_before_launching_script(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage1_specs = root / "artifacts" / "stage1_specs"
            stage1_specs.mkdir(parents=True)
            csv_path = stage1_specs / "architecture_mapping_preview.csv"
            workbook_path = stage1_specs / "architecture_mapping_preview.xlsx"
            row = {
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "Supported by reviewed evidence.",
                "lineage_mode": "normal_hierarchical",
            }
            self._write_csv(csv_path, [row])
            self._write_workbook(workbook_path, [row])
            workbook = load_workbook(workbook_path)
            workbook[ARCHITECTURE_SHEET]["D2"] = "Controller"
            workbook.save(workbook_path)
            workbook.close()

            def run_script(*args, **kwargs):
                with csv_path.open(encoding="utf-8-sig", newline="") as handle:
                    self.assertEqual(next(csv.DictReader(handle))["approved_block"], "Controller")
                return SimpleNamespace(returncode=0)

            with patch.object(workflow_cli, "run_background", side_effect=run_script):
                self.assertEqual(workflow_cli._run_python(root, "scripts/dummy.py", False), 0)

    def test_generated_workbook_has_explicit_decision_dropdown_and_row_validity_formatting(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            self._write_csv(csv_path, [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "Controller",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "supported",
                "lineage_mode": "normal_hierarchical",
            }])

            workbook_path = _write_mapping_workbook(csv_path)
            workbook = load_workbook(workbook_path, data_only=False)
            try:
                sheet = workbook["Architecture Mapping Review"]
                self.assertFalse(sheet.protection.sheet)
                decision_column = FIELDS.index("review_decision") + 1
                decision_cell = sheet.cell(row=2, column=decision_column)
                self.assertEqual(decision_cell.value, "pending_review")
                self.assertFalse(decision_cell.protection.locked)
                self.assertFalse(str(decision_cell.value).startswith("="))

                validations = list(sheet.data_validations.dataValidation)
                self.assertTrue(any(
                    validation.formula1 == "'Approved Block Choices'!$G$2:$G$6"
                    and decision_cell.coordinate in str(validation.sqref)
                    for validation in validations
                ))
                choices = workbook["Approved Block Choices"]
                self.assertEqual(
                    [choices.cell(row=row, column=7).value for row in range(2, 7)],
                    ["pending_review", "approved", "reassigned", "rejected", "needs_clarification"],
                )

                formulas = [
                    formula
                    for rules in sheet.conditional_formatting._cf_rules.values()
                    for rule in rules
                    for formula in (rule.formula or [])
                ]
                self.assertTrue(any('$C2="approved"' in formula for formula in formulas))
                self.assertFalse(any('$C2="accepted"' in formula for formula in formulas))
                self.assertTrue(any("NOT(AND(" in formula for formula in formulas))
                self.assertTrue(any("$C2" in formula for formula in formulas))
                self.assertFalse(any("$C$2" in formula for formula in formulas))
                ranges = [str(range_string) for range_string in sheet.conditional_formatting]
                self.assertTrue(any("C2" in range_string for range_string in ranges))
                self.assertFalse(any("A2:I2" in range_string for range_string in ranges))
                self.assertFalse(any(cell.data_type == "f" for cell in sheet[1] + sheet[2]))
            finally:
                workbook.close()

    def test_approved_row_uses_green_conditional_formatting_only_on_editable_cells(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            self._write_csv(csv_path, [{
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "approved",
                "approved_block": "Controller",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "supported",
                "lineage_mode": "normal_hierarchical",
            }])
            workbook_path = _write_mapping_workbook(csv_path)
            workbook = load_workbook(workbook_path, data_only=False)
            try:
                sheet = workbook["Architecture Mapping Review"]
                editable_columns = {
                    index + 1 for index, field in enumerate(FIELDS)
                    if field in {
                        "approved_classification", "review_decision", "approved_block",
                        "reviewer_notes", "allocation_class", "owning_target",
                        "allocation_rationale", "lineage_mode",
                    }
                }
                for column in editable_columns:
                    self.assertEqual(sheet.cell(row=2, column=column).fill.fgColor.rgb, "FFC6EFCE")
                self.assertNotEqual(sheet.cell(row=2, column=1).fill.fgColor.rgb, "00C6EFCE")
                self.assertTrue(any(
                    'C2="approved"' in formula
                    for rules in sheet.conditional_formatting._cf_rules.values()
                    for rule in rules
                    for formula in (rule.formula or [])
                ))
            finally:
                workbook.close()

    def test_manual_pending_to_approved_has_red_initial_fill_and_green_rule(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            csv_path = root / "architecture_mapping_preview.csv"
            row = {
                "requirement_id": "REQ-1",
                "approved_classification": "Digital",
                "review_decision": "pending_review",
                "approved_block": "Controller",
                "reviewer_notes": "",
                "allocation_class": "block_local_digital",
                "owning_target": "Digital IPOS",
                "allocation_rationale": "supported",
                "lineage_mode": "normal_hierarchical",
            }
            self._write_csv(csv_path, [row])
            workbook_path = _write_mapping_workbook(csv_path)
            workbook = load_workbook(workbook_path, data_only=False)
            try:
                sheet = workbook["Architecture Mapping Review"]
                editable_columns = {
                    index + 1 for index, field in enumerate(FIELDS)
                    if field in {
                        "approved_classification", "review_decision", "approved_block",
                        "reviewer_notes", "allocation_class", "owning_target",
                        "allocation_rationale", "lineage_mode",
                    }
                }
                for column in editable_columns:
                    self.assertEqual(sheet.cell(row=2, column=column).fill.fgColor.rgb, "FFFFC7CE")

                sheet.cell(row=2, column=FIELDS.index("review_decision") + 1).value = "approved"
                formulas = [
                    formula
                    for rules in sheet.conditional_formatting._cf_rules.values()
                    for rule in rules
                    for formula in (rule.formula or [])
                ]
                decision_column_letter = "C"
                self.assertTrue(any(
                    f'${decision_column_letter}2="approved"' in formula
                    for formula in formulas
                ))
                self.assertTrue(any(
                    f'${decision_column_letter}2="approved"' in formula
                    for formula in formulas
                ))
            finally:
                workbook.close()


if __name__ == "__main__":
    unittest.main()
