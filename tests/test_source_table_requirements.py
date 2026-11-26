import csv
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from generate_stage2_specs import _prefill_mapping_allocations
from ingest_primary_canonical import prepare_primary_ingestion, synchronize_primary_source_tables
from merge_engine import merge_staging_batch, register_staged_ingestion
from canonical_store import connect
from run_drs_gen_spec_agent import _dedicated_source_label, _read_requirements
import crosscheck_stage1_requirements_rag as rag_crosscheck
import generate_stage1_requirements as stage1
from source_table_requirements import (
    memory_map_requirement_statement,
    parse_interconnect_memory_map_page,
    render_interconnect_memory_map_table,
)


_HEADER = (
    "  AHB base start     AHB base end         Address block          Direct           Req_ID\n"
    "     address             address                              Access\n"
)
_SAMPLE_ROWS = (
    "   0x0_0000           0x0_00FF       SAMPLE BLOCK           N.A. with    [MAP_REQ_01]\n"
    "                                     WRAPPED             exception\n"
    "                                                                      (see 2.4)\n"
    "   0x0_0100           0x0_01FF          RESERVED                    [MAP_REQ_02]\n"
    "   0x0_0200           0x0_02FF          NOT USED\n"
    "                                        Table 8: Memory Map\n"
)


def _parse_sample(rows=_SAMPLE_ROWS):
    return parse_interconnect_memory_map_page(
        "11.2. XBAR Memory Mapping\n\n" + _HEADER + "\n" + rows,
        source_file="specs/device.pdf",
        source_revision_sha256="a" * 64,
        page=35,
        req_id_pattern=re.compile(r"(?P<reqid>MAP_REQ_\d+)", re.IGNORECASE),
    )


class SourceTableRequirementTests(unittest.TestCase):
    def test_s2_handoff_admits_missing_table_facts_without_approving_mappings_or_changing_old_rows(self):
        metadata_rows = _parse_sample()
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "config/project_context.json").write_text(
                json.dumps({"project_name": "demo", "source_spec_path": "specs/device.pdf"}), encoding="utf-8",
            )
            stage1 = root / "artifacts/stage1_requirements"
            stage1.mkdir(parents=True)
            rows = [{
                "id": item["source_req_id"], "source_req_id": item["source_req_id"],
                "requirement_statement": memory_map_requirement_statement(item),
                "category": "Digital", "source": "Paragraph 006 (page 35)",
                "source_section_owner": item["source_section"],
                "source_table_metadata_json": json.dumps(item),
                "derivation_kind": item["kind"],
            } for item in metadata_rows]
            with (stage1 / "requirements_summary.csv").open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            existing = {"id": "OLD_REQ", "source_req_id": "OLD_REQ",
                        "requirement_statement": "Keep the existing source requirement.", "reviewer_notes": "Keep reviewer history"}
            corpus = stage1 / "integrated_requirements.csv"
            with corpus.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(existing))
                writer.writeheader()
                writer.writerow(existing)
            with self.assertRaisesRegex(ValueError, "passing Stage 1 gate"):
                synchronize_primary_source_tables(root)
            result = root / "artifacts/orchestrator/stage_01_result.md"
            result.parent.mkdir()
            result.write_text("- Status: PASS\n", encoding="utf-8")
            with patch.object(rag_crosscheck, "_rag_check_source_table", return_value=("ok", "cached_source_table_replay")):
                self.assertEqual(synchronize_primary_source_tables(root), 2)
                self.assertEqual(synchronize_primary_source_tables(root), 0)
                with corpus.open(encoding="utf-8", newline="") as handle:
                    exported = list(csv.DictReader(handle))
                self.assertEqual(len(exported), 3)
                self.assertTrue(all(exported[0][key] == value for key, value in existing.items()))
                self.assertEqual(
                    [json.loads(row["source_table_metadata_json"]) for row in exported[1:]], metadata_rows,
                )
                connection = connect(root)
                try:
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM architecture_mappings").fetchone()[0], 0)
                    spec_id = connection.execute("SELECT source_spec_id FROM source_specs").fetchone()[0]
                    connection.execute(
                        """INSERT INTO source_revisions(source_revision_id, source_spec_id, revision_number,
                             content_fingerprint, ingestion_timestamp, metadata_json)
                           VALUES ('original-document-revision', ?, 'original', 'original-fingerprint', 'before', '{}')""",
                        (spec_id,),
                    )
                    connection.commit()
                finally:
                    connection.close()
                self.assertEqual(synchronize_primary_source_tables(root), 0)
                connection = connect(root)
                try:
                    modes = connection.execute("SELECT source_revision_id, metadata_json FROM source_revisions").fetchall()
                    extensions = [item for item in modes if json.loads(item["metadata_json"]).get("ingestion_mode") == "source_table_extension"]
                    self.assertEqual(len(extensions), 1)
                    self.assertNotEqual(extensions[0]["source_revision_id"], "original-document-revision")
                    connection.execute("UPDATE canonical_requirement_revisions SET requirement_text='Existing reviewed fact'")
                    connection.commit()
                finally:
                    connection.close()
                before_conflict = corpus.read_bytes()
                with self.assertRaisesRegex(ValueError, "explicit revision review"):
                    synchronize_primary_source_tables(root)
                self.assertEqual(corpus.read_bytes(), before_conflict)

    def test_stage1_producer_preserves_standard_source_and_required_table_line_contract(self):
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root))
        text = "11.2. XBAR Memory Mapping\n\n" + _HEADER + "\n" + _SAMPLE_ROWS
        evidence = {"source_file": "specs/device.pdf", "page": 35, "source_sha256": "a" * 64, "text": text}
        with patch.object(stage1, "_load_project_context", return_value={"source_spec_path": "specs/device.pdf"}), \
                patch.object(stage1, "TABLE_REQID_RE", re.compile(r"(?P<reqid>MAP_REQ_\d+)")), \
                patch("retrieval.source_context.retrieve_cached_page_evidence", return_value=evidence):
            rows = stage1._extract_interconnect_memory_map_candidates(root, 35, text.splitlines())
        self.assertEqual(len(rows), 2)
        for row in rows:
            self.assertRegex(row.source, rag_crosscheck.SOURCE_FORMAT_RE)
            provenance = row.source_table_metadata["provenance"]
            self.assertIn(
                f"table_line_info=page35:lines[{provenance['line_start']}-{provenance['line_end']}]",
                row.note,
            )

    def test_rag_crosscheck_replays_typed_fields_instead_of_prose_overlap(self):
        metadata = _parse_sample()[0]
        row = {
            "source_req_id": metadata["source_req_id"],
            "requirement_statement": memory_map_requirement_statement(metadata),
            "source_table_metadata_json": json.dumps(metadata),
            "derivation_kind": metadata["kind"],
        }
        evidence = {"source_sha256": "a" * 64,
                    "text": "11.2. XBAR Memory Mapping\n\n" + _HEADER + "\n" + _SAMPLE_ROWS}
        root = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(root))
        with patch.object(rag_crosscheck, "_load_project_context", return_value={"source_spec_path": "specs/device.pdf"}), \
                patch.object(rag_crosscheck, "TABLE_REQID_RE", re.compile(r"(?P<reqid>MAP_REQ_\d+)")), \
                patch("retrieval.source_context.retrieve_cached_page_evidence", return_value=evidence):
            self.assertEqual(rag_crosscheck._rag_check_source_table(row, root), ("ok", "cached_source_table_replay"))
            changed = dict(row, requirement_statement="Unsupported replacement statement.")
            self.assertEqual(rag_crosscheck._rag_check_source_table(changed, root)[0], "fail")
            forged = json.loads(row["source_table_metadata_json"])
            forged["fields"]["end_address"] = "0x0_FFFF"
            self.assertEqual(
                rag_crosscheck._rag_check_source_table(
                    dict(row, source_table_metadata_json=json.dumps(forged)), root,
                )[0],
                "fail",
            )
            evidence["source_sha256"] = "b" * 64
            self.assertEqual(rag_crosscheck._rag_check_source_table(row, root)[0], "fail")

    def test_navigation_entries_do_not_require_a_memory_map_table(self):
        for heading in (
            "11.2. XBAR Memory Mapping ......................... 34",
            "11.2. XBAR Memory Mapping                          34",
        ):
            with self.subTest(heading=heading):
                rows = parse_interconnect_memory_map_page(
                    "Table of Contents\n" + heading + "\n12. Operating Modes .... 35\n",
                    source_file="specs/device.pdf",
                    source_revision_sha256="a" * 64,
                    page=2,
                    req_id_pattern=re.compile(r"(?P<reqid>MAP_REQ_\d+)", re.IGNORECASE),
                )
                self.assertEqual(rows, [])

    def test_real_section_after_navigation_preserves_native_title(self):
        rows = parse_interconnect_memory_map_page(
            "Table of Contents\n11.2. XBAR Memory Mapping ........ 34\n\n"
            "11.2. XBAR Memory Mapping\n\n" + _HEADER + "\n" + _SAMPLE_ROWS,
            source_file="specs/device.pdf",
            source_revision_sha256="a" * 64,
            page=35,
            req_id_pattern=re.compile(r"(?P<reqid>MAP_REQ_\d+)", re.IGNORECASE),
        )
        self.assertEqual([row["source_req_id"] for row in rows], ["MAP_REQ_01", "MAP_REQ_02"])
        self.assertTrue(all(row["native_title"] == "XBAR Memory Mapping" for row in rows))

    def test_real_memory_map_section_without_complete_header_stays_blocked(self):
        with self.assertRaisesRegex(ValueError, "no complete native table header"):
            parse_interconnect_memory_map_page(
                "11.2. XBAR Memory Mapping\n" + _SAMPLE_ROWS,
                source_file="specs/device.pdf",
                source_revision_sha256="a" * 64,
                page=35,
                req_id_pattern=re.compile(r"(?P<reqid>MAP_REQ_\d+)", re.IGNORECASE),
            )

    def test_extracts_only_configured_ids_and_joins_wrapped_source_cells(self):
        rows = _parse_sample()
        self.assertEqual(len(rows), 2)
        first = rows[0]
        self.assertEqual(first["source_headers"], [
            "AHB base start address", "AHB base end address", "Address block", "Direct Access", "Req_ID",
        ])
        self.assertEqual(first["source_section"], "11.2. XBAR Memory Mapping")
        self.assertEqual(first["table_caption"], "Table 8: Memory Map")
        self.assertEqual(first["fields"], {
            "start_address": "0x0_0000",
            "end_address": "0x0_00FF",
            "address_block": "SAMPLE BLOCK WRAPPED",
            "access": "N.A. with exception (see 2.4)",
        })
        self.assertEqual(first["native_fields"]["Req_ID"], "[MAP_REQ_01]")
        self.assertEqual(rows[1]["fields"]["access"], "")
        self.assertNotIn("NOT USED", " ".join(row["fields"]["address_block"] for row in rows))
        self.assertGreater(first["provenance"]["span_end_char"], first["provenance"]["span_start_char"])
        self.assertEqual(len(first["provenance"]["span_sha256"]), 64)

    def test_rejects_duplicate_or_incomplete_id_rows(self):
        duplicated = _SAMPLE_ROWS.replace(
            "[MAP_REQ_02]", "[MAP_REQ_01]", 1,
        )
        with self.assertRaisesRegex(ValueError, "Duplicate memory-map source Req_ID"):
            _parse_sample(duplicated)
        incomplete = _SAMPLE_ROWS.replace(
            "0x0_0100           0x0_01FF", "0x0_0100", 1,
        )
        with self.assertRaisesRegex(ValueError, "incomplete address cells"):
            _parse_sample(incomplete)

    def test_renders_dedicated_source_table_and_snapshot_lineage(self):
        rows = _parse_sample()
        statement = memory_map_requirement_statement(rows[0])
        self.assertIn("SAMPLE BLOCK WRAPPED", statement)
        self.assertIn("0x0_0000", statement)
        rendered = "\n".join(render_interconnect_memory_map_table([
            (rows[0], "DRS-REQ-101", "SRS-REQ-101"),
            (rows[1], "DRS-REQ-102", "SRS-REQ-102"),
        ]))
        self.assertIn("Table 8: Memory Map", rendered)
        self.assertIn("AHB base start address", rendered)
        self.assertIn("[MAP_REQ_01]", rendered)
        self.assertIn("DRS-REQ-101", rendered)
        self.assertIn("SRS-REQ-102", rendered)

    def test_mapping_prefill_routes_new_row_to_pending_top_digital_drs(self):
        metadata = _parse_sample()[0]
        row = {
            "requirement_id": "MAP_REQ_01",
            "requirement_statement": memory_map_requirement_statement(metadata),
            "source": "specs/device.pdf page 35 | 11.2. XBAR Memory Mapping",
            "candidate_block": "Unassigned",
            "approved_classification": "Digital",
            "review_decision": "pending_review",
            "approved_block": "",
            "allocation_class": "",
            "owning_target": "",
            "allocation_rationale": "",
            "lineage_mode": "",
            "source_origin_req_ids": "MAP_REQ_01",
            "hierarchy_parent_req_ids": "",
            "lineage_candidate_parent_req_ids": "",
            "owning_domain": "Digital",
            "reviewer_notes": "",
            "source_table_metadata_json": json.dumps(metadata),
        }
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mapping.csv"
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            _prefill_mapping_allocations(path, {}, {"Unassigned": {}})
            with path.open("r", encoding="utf-8", newline="") as handle:
                mapped = next(csv.DictReader(handle))
        self.assertEqual(mapped["approved_classification"], "Digital")
        self.assertEqual(mapped["allocation_class"], "top_digital_architecture")
        self.assertEqual(mapped["owning_target"], "DRS")
        self.assertEqual(mapped["approved_block"], "")
        self.assertEqual(mapped["review_decision"], "pending_review")

    def test_primary_ingestion_preserves_cached_span_fields_and_revision(self):
        metadata = _parse_sample()[0]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "config/project_context.json").write_text(
                json.dumps({"project_name": "demo", "source_spec_path": "specs/device.pdf"}),
                encoding="utf-8",
            )
            summary_path = root / "artifacts/stage1_requirements/requirements_summary.csv"
            summary_path.parent.mkdir(parents=True)
            row = {
                "source_req_id": metadata["source_req_id"],
                "requirement_statement": memory_map_requirement_statement(metadata),
                "category": "Digital",
                "source": "specs/device.pdf page 35",
                "source_section_owner": metadata["source_section"],
                "source_table_metadata_json": json.dumps(metadata),
            }
            with summary_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            ingestion_dir = prepare_primary_ingestion(root)
            with (ingestion_dir / "normalized_requirements.csv").open("r", encoding="utf-8", newline="") as handle:
                staged = next(csv.DictReader(handle))
        self.assertEqual(staged["source_revision"], "a" * 64)
        self.assertEqual(staged["source_page"], "35")
        self.assertEqual(staged["source_section"], metadata["source_section"])
        self.assertIn(f"chars{metadata['provenance']['span_start_char']}-{metadata['provenance']['span_end_char']}", staged["source_chunk_id"])
        self.assertEqual(json.loads(staged["source_table_metadata_json"])["source_req_id"], metadata["source_req_id"])

    def test_primary_canonical_merge_persists_revision_and_provenance_metadata(self):
        metadata = _parse_sample()[0]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config").mkdir()
            (root / "config/project_context.json").write_text(
                json.dumps({"project_name": "demo", "source_spec_path": "specs/device.pdf"}),
                encoding="utf-8",
            )
            summary_path = root / "artifacts/stage1_requirements/requirements_summary.csv"
            summary_path.parent.mkdir(parents=True)
            row = {
                "source_req_id": metadata["source_req_id"],
                "requirement_statement": memory_map_requirement_statement(metadata),
                "category": "Digital",
                "source": "specs/device.pdf page 35",
                "source_section_owner": metadata["source_section"],
                "derivation_kind": "top_level_interconnect_memory_map",
                "source_table_metadata_json": json.dumps(metadata),
            }
            with summary_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=list(row))
                writer.writeheader()
                writer.writerow(row)
            staging_batch_id = register_staged_ingestion(root, prepare_primary_ingestion(root))
            merge_staging_batch(
                root,
                project_id="demo",
                staging_batch_id=staging_batch_id,
                approved_by="test reviewer",
            )
            connection = connect(root)
            try:
                revision = connection.execute(
                    """SELECT crr.metadata_json, rp.source_page, rp.source_section, rp.source_chunk_id,
                              rp.metadata_json AS provenance_metadata_json
                         FROM canonical_requirement_revisions crr
                         JOIN requirement_provenance rp ON rp.revision_id = crr.revision_id
                        WHERE crr.canonical_requirement_id IN (
                            SELECT canonical_requirement_id FROM canonical_requirements
                             WHERE source_req_id = ?
                        )""",
                    (metadata["source_req_id"],),
                ).fetchone()
            finally:
                connection.close()
        self.assertIsNotNone(revision)
        canonical_metadata = json.loads(revision["metadata_json"])
        provenance_metadata = json.loads(revision["provenance_metadata_json"])
        self.assertEqual(canonical_metadata["source_table_metadata"], metadata)
        self.assertEqual(provenance_metadata["source_table_metadata"], metadata)
        self.assertEqual(revision["source_page"], "35")
        self.assertEqual(revision["source_section"], metadata["source_section"])
        self.assertIn("chars", revision["source_chunk_id"])

    def test_drs_requirement_reader_keeps_typed_memory_map_row(self):
        metadata = _parse_sample()[0]
        row = {
            "id": "MAP_REQ_01",
            "source_req_id": "MAP_REQ_01",
            "requirement_statement": memory_map_requirement_statement(metadata),
            "source": "specs/device.pdf page 35 | 11.2. XBAR Memory Mapping",
            "source_section_owner": metadata["source_section"],
            "category": "Digital",
            "requirement_type": "functional",
            "source_table_metadata_json": json.dumps(metadata),
        }
        with tempfile.TemporaryDirectory() as directory:
            summary_path = Path(directory) / "artifacts/stage1_requirements/requirements_summary.csv"
            requirements = _read_requirements(summary_path, input_rows=(row,))
        self.assertEqual(len(requirements), 1)
        self.assertEqual(_dedicated_source_label(requirements[0]), metadata["source_section"])
        self.assertEqual(requirements[0].source_table_metadata["source_req_id"], "MAP_REQ_01")


if __name__ == "__main__":
    unittest.main()
