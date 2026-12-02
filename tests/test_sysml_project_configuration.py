import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from convert_srs_to_sysml import _write_model
from extract_source_io_catalog import _owner_for_title
from generate_architecture_sysml import build_model
from authority_consistency_scan import scan
from project_configuration import (
    DEFAULT_SYSML_MODEL_PATH,
    ProjectConfigurationError,
    project_id,
    resolve_sysml_model_address,
    sysml_system_definition,
)
from source_io_coverage import _applicable
from validate_downstream_coherence import _check_ipos_source_port_coverage


class SysMLProjectConfigurationTests(unittest.TestCase):
    def write_context(self, root, **values):
        path = root / "config/project_context.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(values), encoding="utf-8")
        return path

    def test_project_identity_and_root_model_path_come_from_context(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.write_context(
                root,
                project_name="DemoValve",
                sysml_model_path="artifacts/stage2_mirco_arc/sysml/ValveSystem.sysml",
            )

            address = resolve_sysml_model_address(root)

            self.assertEqual(project_id(root), "DemoValve")
            self.assertEqual(address.system_path.name, "ValveSystem.sysml")
            self.assertEqual(sysml_system_definition(root), "ValveSystem")

    def test_manifest_selects_root_model_and_must_match_config(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.write_context(
                root,
                project_name="DemoConveyor",
                sysml_model_path="artifacts/stage2_mirco_arc/sysml/ConveyorSystem.sysml",
            )
            manifest = root / "artifacts/stage2_mirco_arc/architecture_model_manifest.json"
            manifest.parent.mkdir(parents=True)
            manifest.write_text(json.dumps({
                "model_path": "artifacts/stage2_mirco_arc/sysml/ConveyorSystem.sysml",
            }), encoding="utf-8")

            address = resolve_sysml_model_address(root)

            self.assertEqual(address.findings, ())
            self.assertEqual(address.system_path.name, "ConveyorSystem.sysml")
            self.assertEqual(sysml_system_definition(root), "ConveyorSystem")

            manifest.write_text(json.dumps({
                "model_path": "artifacts/stage2_mirco_arc/sysml/OtherSystem.sysml",
            }), encoding="utf-8")
            self.assertIn("SYSML_SYSTEM_MODEL_CONFIG_MISMATCH", resolve_sysml_model_address(root).findings)
            with self.assertRaises(ProjectConfigurationError):
                sysml_system_definition(root)

    def test_invalid_project_model_path_is_rejected(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            self.write_context(root, project_name="BadProject", sysml_model_path="../private/Other.sysml")

            with self.assertRaisesRegex(ProjectConfigurationError, "sysml_model_path"):
                resolve_sysml_model_address(root)

    def test_missing_context_uses_generic_not_project_specific_default(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)

            address = resolve_sysml_model_address(root)

            self.assertEqual(address.system_path, (root / DEFAULT_SYSML_MODEL_PATH).resolve())
            self.assertEqual(sysml_system_definition(root), "SystemArchitecture")

    def test_source_io_root_owner_is_derived_from_system_definition(self):
        self.assertEqual(
            _owner_for_title("I/O List", set(), "ValveSystem"),
            ("ValveSystem", "approved"),
        )
        self.assertEqual(
            _owner_for_title("Digital I/O List", set(), "ValveSystem"),
            ("Digital Subsystem", "approved"),
        )

    def test_io_table_ownership_requires_a_unique_project_inventory_name(self):
        title = "Sample-Driver I/O List"
        self.assertEqual(_owner_for_title(title, {"Sample Driver"}, "ValveSystem"), ("Sample Driver", "approved"))
        for inventory in ({"Driver"}, {"Sample Driver", "Sample_Driver"}):
            self.assertEqual(_owner_for_title(title, inventory, "ValveSystem"), ("", "unresolved"))

    def test_structural_coverage_uses_project_block_category(self):
        table = {"Table title": "Sample Driver I/O List", "Owner": "Sample Driver", "Ownership status": "approved"}
        categories = {"sample driver": "analog_or_mixed"}
        self.assertTrue(_applicable(table, "ars", categories))
        self.assertFalse(_applicable(table, "drs", categories))

    def test_sysml_generators_emit_the_configured_system_definition(self):
        scope = SimpleNamespace(
            require_valid=lambda: None,
            blocks=(),
            interactions=(),
            system_definition="ValveSystem",
            relation_inventory=None,
        )

        model = build_model([], {}, [], scope=scope)
        self.assertIn("part def ValveSystem {", model)
        self.assertNotIn("part def SystemArchitecture {", model)

        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "requirements.sysml"
            _write_model(output, [], [], [], system_name="ValveSystem")
            generated = output.read_text(encoding="utf-8")
            self.assertIn("part def ValveSystem {", generated)
            self.assertNotIn("part def SystemArchitecture {", generated)

    def test_central_port_coverage_excludes_configured_structural_owner(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog = [
                {"Ownership status": "approved", "Owner": "ValveSystem", "Port name": "VIN", "Direction": "input"},
                {"Ownership status": "approved", "Owner": "Digital Subsystem", "Port name": "IRQ", "Direction": "output"},
                {"Ownership status": "approved", "Owner": "Control Unit", "Port name": "READY", "Direction": "output"},
            ]
            scope = SimpleNamespace(system_definition="ValveSystem")
            with patch("validate_downstream_coherence._read_trace_rows", return_value=catalog), patch(
                "validate_downstream_coherence.created_ipos_block_directories",
                side_effect=[{"control-unit": root / "control-unit"}, {}],
            ):
                _, summary = _check_ipos_source_port_coverage(root, scope)

            self.assertEqual(summary["expected_rows"], 1)
            self.assertIn("Digital IPOS:Control Unit", summary["blocks"])

    def test_authority_scan_uses_configured_project_identities(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            scripts = root / "scripts"
            scripts.mkdir()
            self.write_context(
                root,
                project_name="DemoValve",
                sysml_model_path="artifacts/stage2_mirco_arc/sysml/ValveSystem.sysml",
            )
            (scripts / "run_stage_demo.py").write_text(
                'PROJECT_ID = "DemoValve"\nSYSTEM = "ValveSystem"\n',
                encoding="utf-8",
            )

            findings = scan(root)

            self.assertEqual(
                [finding.line for finding in findings if finding.code == "hardcoded_project_identifier"],
                [1, 2],
            )


if __name__ == "__main__":
    unittest.main()
