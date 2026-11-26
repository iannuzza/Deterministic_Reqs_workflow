import ast
import csv
import inspect
import json
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_drs_gen_spec_agent as generator
from traceability_rules import check_snapshot_covers_alignment
from traceability_hierarchy_coverage import write_hierarchy_coverage_report
from validate_downstream_coherence import validate_generated_drs


class SpecSnapshotIndependenceTests(unittest.TestCase):
    def test_generators_do_not_request_other_document_inputs(self):
        for name in ("run_srs_gen_spec_agent.py", "run_ars_gen_spec_agent.py",
                     "run_drs_gen_spec_agent.py", "generate_ipos_specs.py"):
            with self.subTest(script=name):
                source = (ROOT / "scripts" / name).read_text(encoding="utf-8-sig")
                for node in ast.walk(ast.parse(source)):
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                        if node.func.id == "validate_generation_inputs":
                            self.assertFalse(any(key.arg == "upstream_stages" for key in node.keywords))
                if name in {"run_ars_gen_spec_agent.py", "run_drs_gen_spec_agent.py"}:
                    self.assertNotIn("stage3_srs", source)
        for name in ("validate_stage4_ars_gate.py", "validate_stage5_drs_gate.py",
                     "run_drs_crosscheck_agent.py"):
            source = (ROOT / "scripts" / name).read_text(encoding="utf-8-sig")
            self.assertNotIn("stage3_srs", source)
            self.assertNotIn("stage_03_srs", source)

    def test_covers_are_bound_to_the_exact_frozen_document_source(self):
        for document in ("ARS", "DRS"):
            rows = [{f"{document.lower()}_req_id": f"{document}-REQ-001", "source_req_id": "SOURCE_001"}]
            for covers, targets, accepted in (
                ("SOURCE_001", {"SOURCE_001": document}, True),
                ("SRS-REQ-001", {"SOURCE_001": document}, False),
                ("SOURCE_002", {"SOURCE_001": document}, False),
                ("SOURCE_001", {"SOURCE_001": "SRS"}, False),
                ("SOURCE_001", {}, False),
                ("SOURCE_001\nCovers: SOURCE_002", {"SOURCE_001": document}, False),
                ("", {"SOURCE_001": document}, False),
            ):
                with self.subTest(document=document, covers=covers, targets=targets):
                    text = f"**[{document}-REQ-001] Requirement:**\nThe device shall coordinate reset.\nCovers: {covers}\n"
                    findings = check_snapshot_covers_alignment(text, rows, targets, document=document)
                    self.assertEqual(not findings, accepted)

    def test_both_ipos_consumers_use_frozen_text_and_parent_lineage_only(self):
        import generate_ipos_specs as ipos
        for kind in ("digital", "analog"):
            for parents, lineage, expected_covers in (("", "direct_source", "SOURCE_001"),
                                                      ("PARENT_001;PARENT_002", "split_lineage", "PARENT_001;PARENT_002")):
                with self.subTest(kind=kind, lineage=lineage), TemporaryDirectory() as directory:
                    root = Path(directory)
                    (root / "config").mkdir()
                    (root / "config/project_context.json").write_text(json.dumps({}), encoding="utf-8")
                    snapshot = SimpleNamespace(
                        snapshot_id="snap-current", source_path=root / "canonical.sqlite",
                        rows=[{"source_req_id": "SOURCE_001", "requirement_statement": "Approved frozen text."}])
                    allocation = {
                        "owning_target": f"{kind.capitalize()} IPOS", "approved_block": "Module A",
                        "allocation_class": f"block_local_{kind}", "hierarchy_parent_req_ids": parents,
                        "lineage_mode": lineage,
                    }
                    contract = SimpleNamespace(
                        allocation=lambda _: allocation, descriptive_context=lambda *a, **k: (),
                        shared_descriptive_context=lambda *a, **k: ())
                    with patch.object(ipos, "resolve_complete_authoritative_input", return_value=(snapshot, {})), \
                            patch("frozen_review.resolve_review_bundle", return_value={"architecture_profile": {}, "figures": []}), \
                            patch.object(ipos, "resolve_downstream_contract", return_value=contract), \
                            patch.object(ipos, "validate_generation_inputs", return_value={"decision": "PASS"}) as validate, \
                            patch.object(ipos, "_read_csv", side_effect=AssertionError("other document read")), \
                            patch.object(ipos, "_inventory_blocks", return_value=["Module A"]), \
                            patch.object(ipos, "approved_snapshot_candidate_rows", return_value=[]), \
                            patch("ipos_blocker_review.assess_ipos_blocks", return_value=[{"block": "Module A", "status": "READY"}]), \
                            patch.object(ipos, "_require_ipos_claim_preflights",
                                         side_effect=RuntimeError("stop before publication")) as preflight:
                        with self.assertRaisesRegex(RuntimeError, "stop before publication"):
                            ipos.generate(root, kind, snapshot_id=snapshot.snapshot_id, block="Module A")
                        validate.assert_called_once_with(root, snapshot.snapshot_id)
                        rows = preflight.call_args.args[3]
                        self.assertEqual(len(rows), 1)
                        self.assertEqual(rows[0]["requirement_statement"], "Approved frozen text.")
                        self.assertEqual(rows[0]["covers_upstream_req_id"], expected_covers)

    def test_frozen_statements_are_not_replaced_by_generated_srs_text(self):
        rows = ({"source_req_id": "SOURCE_001", "requirement_statement": "The device shall coordinate reset.",
                 "category": "DIG"},)
        with TemporaryDirectory() as directory:
            requirements = generator._read_requirements(Path(directory) / "unused.csv", rows)
        self.assertEqual(requirements[0].statement, rows[0]["requirement_statement"])
        self.assertNotIn("_read_srs", inspect.getsource(generator))
        statements = generator._connection_matrix_statements([
            {"Requirement IDs": "CELL_001;CELL_002", "From block": "Core", "To block": "Queue"},
        ])
        self.assertEqual(statements, {
            "CELL_001": "The Core block shall be connected to the Queue block.",
            "CELL_002": "The Core block shall be connected to the Queue block.",
        })

    def test_scoped_coverage_does_not_read_any_other_document(self):
        contract = SimpleNamespace(snapshot_id="snap-current", source_ids_for_target=lambda _: {"SOURCE_001"})
        with TemporaryDirectory() as directory:
            root = Path(directory)
            stage = root / "artifacts/stage5_drs"
            stage.mkdir(parents=True)
            trace = stage / "drs_traceability_matrix.csv"
            with trace.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, ["source_req_id", "snapshot_id"])
                writer.writeheader()
                writer.writerow({"source_req_id": "SOURCE_001", "snapshot_id": "snap-current"})
            with patch("traceability_hierarchy_coverage.resolve_downstream_contract", return_value=contract), \
                    patch("traceability_hierarchy_coverage._central_edge_statistics",
                          side_effect=AssertionError("cross-document graph read")):
                report = write_hierarchy_coverage_report(root, "snap-current", document="DRS")
                self.assertIn("1 / 1 (100.0%)", report.read_text(encoding="utf-8"))
                trace.write_text("source_req_id,snapshot_id\nSOURCE_001,snap-stale\n", encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "selected snapshot"):
                    write_hierarchy_coverage_report(root, "snap-current", document="DRS")

    def test_drs_completion_keeps_its_own_checks_and_never_checks_srs(self):
        for trace_findings, shared_findings in (([], []), (["DRS_TRACE_STALE"], []), ([], ["shared_audit_changed"])):
            with self.subTest(trace=trace_findings, shared=shared_findings):
                contract = SimpleNamespace(snapshot_id="snap-current", expected={})
                with patch("validate_downstream_coherence.validate_generation_inputs", return_value={"findings": []}), \
                        patch("validate_downstream_coherence.resolve_downstream_contract", return_value=contract), \
                        patch("validate_downstream_coherence._check_srs_artifact_coherence",
                              side_effect=AssertionError("SRS dependency")), \
                        patch("validate_downstream_coherence._read_csv", return_value=([], [])), \
                        patch("validate_downstream_coherence._check_trace_artifact", return_value=trace_findings), \
                        patch("validate_downstream_coherence.validate_drs_document_contract", return_value=[]), \
                        patch("run_drs_gen_spec_agent.validate_drs_descriptive_artifacts", return_value=[]), \
                        patch("workflow_routing.validate_shared_descriptive_artifacts", return_value=shared_findings) as shared, \
                        patch("validate_downstream_coherence.validate_document_author_fields", return_value=[]), \
                        patch.object(Path, "exists", return_value=True):
                    result = validate_generated_drs(ROOT, "snap-current")
                self.assertEqual(result["decision"], "BLOCK_DOWNSTREAM" if trace_findings or shared_findings else "PASS")
                self.assertEqual(shared.call_args.kwargs["document"], "DRS")
                self.assertEqual(shared.call_count, 1)

    def test_s2b_is_the_only_downstream_authority_in_both_diagrams(self):
        from workflow_gui import WORKFLOW_DIAGRAM_EDGES, WORKFLOW_DIAGRAM_NODES, WORKFLOW_DIAGRAM_NOTES
        authority = {(source, target) for source, target, kind in WORKFLOW_DIAGRAM_EDGES if kind == "authority"}
        self.assertEqual(authority, {
            ("s2b", target) for target in ("stage3", "stage4", "stage5", "stage6", "stage7", "reports", "sysml")
        })
        nodes = {node["id"]: node for node in WORKFLOW_DIAGRAM_NODES}
        self.assertLess(nodes["s2c"]["x"], nodes["s2a"]["x"])
        self.assertLess(nodes["s2a"]["x"], nodes["s2b"]["x"])
        self.assertIn("SOLE AUTHORITY", nodes["s2b"]["label"])
        self.assertTrue(any("execution/control order only" in note for note in WORKFLOW_DIAGRAM_NOTES))


if __name__ == "__main__":
    unittest.main()
