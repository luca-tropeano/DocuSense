"""Test deterministici delle metriche del motore di valutazione RAG."""

import unittest

from app.schemas import EvalRunIn
from app.services.rag_eval import (
    abstention_correct,
    aggregate_metrics,
    build_config,
    citation_precision,
    lexical_overlap,
    ndcg_at_k,
    recall_at_k,
    reciprocal_rank,
)


class RagMetricsTests(unittest.TestCase):
    def setUp(self) -> None:
        self.expected = {"b", "d"}

    def test_recall_at_k_counts_expected_sources_in_top_k(self) -> None:
        self.assertEqual(recall_at_k(["a", "b", "c", "d"], self.expected, 2), 0.5)
        self.assertEqual(recall_at_k(["a", "b", "c", "d"], self.expected, 4), 1.0)
        self.assertEqual(recall_at_k(["a", "c"], self.expected, 2), 0.0)

    def test_reciprocal_rank_uses_first_relevant_result(self) -> None:
        self.assertEqual(reciprocal_rank(["a", "b", "d"], self.expected), 0.5)
        self.assertEqual(reciprocal_rank(["d", "a"], self.expected), 1.0)
        self.assertEqual(reciprocal_rank(["a", "c"], self.expected), 0.0)

    def test_ndcg_prefers_higher_ranks(self) -> None:
        first = ndcg_at_k(["b", "a", "d"], self.expected, 3)
        last = ndcg_at_k(["a", "c", "b"], self.expected, 3)
        self.assertGreater(first, last)
        self.assertEqual(ndcg_at_k(["b", "d"], self.expected, 2), 1.0)

    def test_citation_precision_ignores_unrelated_citations(self) -> None:
        self.assertEqual(citation_precision(["b", "x"], self.expected), 0.5)
        self.assertEqual(citation_precision(["x", "y"], self.expected), 0.0)
        self.assertEqual(citation_precision([], self.expected), 0.0)

    def test_abstention_matches_expected_behaviour(self) -> None:
        self.assertTrue(abstention_correct(False, "Il cervelletto coordina i movimenti [1]."))
        self.assertFalse(abstention_correct(False, "Non trovo la risposta nei documenti caricati."))
        self.assertTrue(abstention_correct(True, "Non trovo la risposta nei documenti caricati."))
        self.assertFalse(abstention_correct(True, "La risposta è nel documento [1]."))

    def test_lexical_overlap_handles_empty_input(self) -> None:
        self.assertEqual(lexical_overlap("cervelletto movimento", "il cervelletto coordina il movimento"), 1.0)
        self.assertEqual(lexical_overlap("", "testo"), 0.0)
        self.assertEqual(lexical_overlap("parola sconosciuta", "altro testo"), 0.0)

    def test_aggregate_ignores_skipped_cases(self) -> None:
        details = [
            {"recall_at_k": 1.0, "mrr": 1.0, "ndcg_at_k": 1.0,
             "citation_precision": 1.0, "faithfulness": 0.8,
             "answer_relevancy": 0.9, "abstention_correct": True, "skipped": False},
            {"recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0,
             "citation_precision": 0.0, "faithfulness": 0.0,
             "answer_relevancy": 0.0, "abstention_correct": False, "skipped": True},
        ]
        metrics = aggregate_metrics(details)
        self.assertEqual(metrics["recall_at_k"], 1.0)
        self.assertEqual(metrics["abstention_accuracy"], 1.0)
        self.assertEqual(metrics["case_count"], 2)
        self.assertEqual(metrics["skipped"], 1)

    def test_build_config_records_rerank_override(self) -> None:
        config = build_config(EvalRunIn(label="RAG v2", mode="rerank", top_k=8))
        self.assertEqual(config["mode"], "rerank")
        self.assertTrue(config["rerank"])
        self.assertEqual(config["top_k"], 8)
        self.assertIn("embed_model", config)
        self.assertIn("hybrid_weights", config)


if __name__ == "__main__":
    unittest.main()
