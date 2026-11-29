"""Lightweight verification test suite for the backend AI and data processing modules.

Tests:
1. Preprocessing (cleaner.py)
2. File loader (file_loader.py)
3. Sentence-BERT Embedder (sbert_embedder.py)
4. Cosine Similarity (similarity.py)
5. Fuzzy Matching (fuzzy_match.py)
6. WoRMS Verifier (worms_verifier.py)
7. Evidence/Confidence Scoring (confidence.py)
8. Entity Resolver (resolver.py) with the two documented benchmark cases:
   - Example 1: Ostichthys acanthorhinus <-> Ostichthys acanthurhinus (MATCH)
   - Example 2: Pterygotrigla hemisticta <-> Pterygotrigla hemistica (NEEDS_TAXONOMY_VERIFICATION)
"""

import os
import sys
import io
import unittest
import numpy as np
import pandas as pd

# Add backend directory to sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.preprocessing.cleaner import (
    strip_string_whitespace,
    standardize_column_names,
    handle_missing_values,
    remove_exact_duplicates,
    DataPreprocessor,
)
from app.utils.file_loader import load_file_dataframe, load_dataset
from app.embeddings.sbert_embedder import SBERTEmbedder, get_sbert_embedder
from app.matching.similarity import cosine_similarity_score, cosine_similarity_matrix
from app.matching.fuzzy_match import fuzzy_similarity, FuzzyMatcher
from app.taxonomy.worms_verifier import verify_species_worms, WoRMSVerifier
from app.entity_resolution.confidence import calculate_evidence_score, ConfidenceScorer
from app.entity_resolution.resolver import (
    EntityResolver,
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
    TAXONOMY_SAME,
    TAXONOMY_CONFLICTING,
    TAXONOMY_UNAVAILABLE,
)


class TestPipelineModules(unittest.TestCase):

    def test_01_preprocessing_cleaner(self):
        """Verify preprocessing helpers preserve scientific data and strip whitespace."""
        raw_data = {
            " Species Name ": ["  Gadus morhua  ", "Salmo salar "],
            "Water Temp (C)": [-1.8, 12.4],  # Sub-zero marine temperature must NOT be converted to NaN
            "Depth (m)": [150, 45],
        }
        df = pd.DataFrame(raw_data)

        # Standardize columns
        df_std = standardize_column_names(df)
        self.assertIn("species_name", df_std.columns)
        self.assertIn("water_temp_c", df_std.columns)
        self.assertIn("depth_m", df_std.columns)

        # Strip whitespace from string fields
        df_clean = strip_string_whitespace(df_std)
        self.assertEqual(df_clean["species_name"].iloc[0], "Gadus morhua")
        self.assertEqual(df_clean["water_temp_c"].iloc[0], -1.8)  # Preserved negative measurement

        # Duplicates check
        df_dup = pd.concat([df_clean, df_clean], ignore_index=True)
        self.assertEqual(len(df_dup), 4)
        df_dedup = remove_exact_duplicates(df_dup)
        self.assertEqual(len(df_dedup), 2)

    def test_02_file_loader(self):
        """Verify CSV and Excel loading and format validation."""
        csv_bytes = b"species_name,catch_kg\nThunnus albacares,520\nKatsuwonus pelamis,340\n"
        stream = io.BytesIO(csv_bytes)
        df = load_file_dataframe(stream, filename="test_landings.csv")
        self.assertEqual(len(df), 2)
        self.assertEqual(list(df.columns), ["species_name", "catch_kg"])

        # Check unsupported format rejection
        with self.assertRaises(ValueError):
            load_file_dataframe(io.BytesIO(b"data"), filename="invalid_file.json")

    def test_03_cosine_similarity(self):
        """Verify sklearn cosine similarity calculation."""
        v1 = np.array([1.0, 0.0, 0.0])
        v2 = np.array([1.0, 0.0, 0.0])
        v3 = np.array([0.0, 1.0, 0.0])

        sim_identical = cosine_similarity_score(v1, v2)
        self.assertAlmostEqual(sim_identical, 1.0, places=5)

        sim_orthogonal = cosine_similarity_score(v1, v3)
        self.assertAlmostEqual(sim_orthogonal, 0.0, places=5)

        matrix = cosine_similarity_matrix([v1, v3])
        self.assertEqual(matrix.shape, (2, 2))
        self.assertAlmostEqual(matrix[0, 0], 1.0, places=5)
        self.assertAlmostEqual(matrix[0, 1], 0.0, places=5)

    def test_04_fuzzy_matching(self):
        """Verify RapidFuzz normalized scoring."""
        score_identical = fuzzy_similarity("Gadus morhua", "Gadus morhua")
        self.assertEqual(score_identical, 1.0)

        # Known typo example: Ostichthys acanthorhinus vs Ostichthys acanthurhinus
        score_typo = fuzzy_similarity("Ostichthys acanthorhinus", "Ostichthys acanthurhinus")
        self.assertAlmostEqual(score_typo, 0.958333, places=5)

        matcher = FuzzyMatcher()
        best = matcher.find_best_matches("Gadus morhua", ["Gadus morhua", "Gadus macrocephalus"], limit=1)
        self.assertEqual(best[0][0], "Gadus morhua")
        self.assertEqual(best[0][1], 1.0)

    def test_05_confidence_scoring(self):
        """Verify evidence scoring explicitly returns non-calibrated evidence."""
        res = calculate_evidence_score(combined_similarity=0.92, taxonomy_status="SAME")
        self.assertIn("evidence_score", res)
        self.assertFalse(res["is_calibrated_probability"])
        self.assertGreater(res["evidence_score"], 0.8)

        # Conflicting taxonomy reduces overall evidence
        res_conflict = calculate_evidence_score(combined_similarity=0.92, taxonomy_status="CONFLICTING")
        self.assertLess(res_conflict["evidence_score"], res["evidence_score"])

    def test_06_worms_verifier_structure(self):
        """Verify WoRMS verifier return structure and graceful error handling."""
        # Non-existent species should return NOT_FOUND without throwing an exception
        res = verify_species_worms("Nonexistentus fakefishxyz", timeout=4)
        self.assertIn(res["verification_status"], ["NOT_FOUND", "UNAVAILABLE"])
        self.assertIn("aphia_id", res)
        self.assertIn("scientific_name", res)

    def test_07_resolver_benchmark_example_1(self):
        """Benchmark Example 1:
        species1: Ostichthys acanthorhinus
        species2: Ostichthys acanthurhinus
        bert_score: 0.922598
        fuzzy_score: 0.958333
        same taxonomy: True
        Expected: MATCH
        """
        resolver = EntityResolver(similarity_threshold=0.85)
        result = resolver.resolve_pair(
            species_1="Ostichthys acanthorhinus",
            species_2="Ostichthys acanthurhinus",
            bert_score=0.922598,
            fuzzy_score=0.958333,
            taxonomy_evidence=True,
        )

        self.assertAlmostEqual(result["bert_score"], 0.922598, places=5)
        self.assertAlmostEqual(result["fuzzy_score"], 0.958333, places=5)
        self.assertAlmostEqual(result["combined_score"], 0.933319, places=5)
        self.assertEqual(result["taxonomy_status"], TAXONOMY_SAME)
        self.assertEqual(result["decision"], DECISION_MATCH)

    def test_08_resolver_benchmark_example_2(self):
        """Benchmark Example 2:
        species1: Pterygotrigla hemisticta
        species2: Pterygotrigla hemistica
        bert_score: 0.980514
        fuzzy_score: 0.978723
        same taxonomy: False / conflicting evidence
        Expected: NEEDS_TAXONOMY_VERIFICATION
        """
        resolver = EntityResolver(similarity_threshold=0.85)
        result = resolver.resolve_pair(
            species_1="Pterygotrigla hemisticta",
            species_2="Pterygotrigla hemistica",
            bert_score=0.980514,
            fuzzy_score=0.978723,
            taxonomy_evidence=False,
        )

        self.assertAlmostEqual(result["bert_score"], 0.980514, places=5)
        self.assertAlmostEqual(result["fuzzy_score"], 0.978723, places=5)
        self.assertAlmostEqual(result["combined_score"], 0.979977, places=5)
        self.assertEqual(result["taxonomy_status"], TAXONOMY_CONFLICTING)
        self.assertEqual(result["decision"], DECISION_NEEDS_VERIFICATION)

    def test_09_resolver_live_sbert_integration(self):
        """End-to-end integration test with live SBERT embeddings generation."""
        embedder = get_sbert_embedder()
        resolver = EntityResolver(embedder=embedder, similarity_threshold=0.85)

        # Resolve pair with live S-BERT and RapidFuzz calculation
        res = resolver.resolve_pair(
            species_1="Ostichthys acanthorhinus",
            species_2="Ostichthys acanthurhinus",
            taxonomy_evidence=True,
        )

        self.assertAlmostEqual(res["bert_score"], 0.922598, places=3)
        self.assertAlmostEqual(res["fuzzy_score"], 0.958333, places=3)
        self.assertAlmostEqual(res["combined_score"], 0.933319, places=3)
        self.assertEqual(res["decision"], DECISION_MATCH)


if __name__ == "__main__":
    unittest.main()
