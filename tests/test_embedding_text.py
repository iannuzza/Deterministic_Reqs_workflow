import unittest

from retrieval.embedding_text import (
    build_block_embedding_text,
    build_requirement_embedding_text,
    validate_embedding_text,
)
from retrieval.models import IndexedEntity


class EmbeddingTextTests(unittest.TestCase):
    def test_entity_builders_preserve_ids_and_technical_terms(self):
        block_text = build_block_embedding_text(
            {"Block": "Speed Controller", "Function": "Format samples", "Inputs": "SPEED_DATA; batch mode"}
        )
        requirement_text = build_requirement_embedding_text(
            {"source_req_id": "DEMO_0104", "Requirement": "The controller shall support clock gating."}
        )
        self.assertIn("Speed Controller", block_text)
        self.assertIn("batch mode", block_text)
        self.assertIn("DEMO_0104", requirement_text)
        self.assertIn("clock gating", requirement_text)

    def test_validation_requires_identity_labels(self):
        validate_embedding_text(IndexedEntity("block:x", "block", "x", "Entity type: block\nName: x"))
        with self.assertRaises(ValueError):
            validate_embedding_text(IndexedEntity("block:y", "block", "y", "Name: y"))
