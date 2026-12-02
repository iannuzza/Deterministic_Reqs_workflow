import tempfile
import unittest
from pathlib import Path

from scripts.benchmark_rag_retrieval import BenchmarkCase, benchmark_mode
from scripts.query_rag_index import _requirement_id_mapping_check


class BenchmarkTests(unittest.TestCase):
    def test_metrics_measure_expected_ids(self):
        result = benchmark_mode(
            queries=[BenchmarkCase("speed", ("b",), "technical")],
            query_fn=lambda _query, _top_k: [{"entity_id": "a"}, {"entity_id": "b"}],
            mode="hybrid-semantic",
        )
        self.assertEqual((result.case_count, result.recall_at_1, result.recall_at_5), (1, 0, 1))
        self.assertEqual(result.mean_reciprocal_rank, 0.5)

    def test_requirement_id_audit_reports_stage1_owner(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = root / "artifacts/stage1_requirements/requirements_summary.csv"
            catalog.parent.mkdir(parents=True)
            catalog.write_text("source_req_id,source_section_owner\nDEMO_0104,Speed Controller\n", encoding="utf-8")
            result = _requirement_id_mapping_check(
                root, "DEMO_0104", [{"chunk_id": 15, "chunk_text": "DEMO_0104 speed control"}],
            )
        self.assertEqual(result["status"], "pass")
        self.assertEqual(result["checks"][0]["expected_owner"], "Speed Controller")
