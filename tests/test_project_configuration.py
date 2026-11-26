import json
import sys
import tempfile
import unittest
from pathlib import Path


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from authority_consistency_scan import scan
from extract_source_io_catalog import _owner_for_title
from project_configuration import (
    DEFAULT_SYSML_MODEL_PATH,
    ProjectConfigurationError,
    project_id,
    resolve_sysml_model_address,
    sysml_system_definition,
)


class ProjectConfigurationTests(unittest.TestCase):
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
