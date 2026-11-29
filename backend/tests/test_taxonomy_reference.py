"""Unit and integration tests for Biodiversity Taxonomy Reference Dataset.

Verifies:
1. CSV parsing and standardization to columns `AphiaID` and `ScientificName`.
2. Database persistence in `taxonomy_references` table.
3. Idempotent import (no duplicates on repeated execution).
4. Exact AphiaID matching vs conflicting AphiaID detection.
5. Entity Resolution pipeline integration using local taxonomy reference.
6. Unified Search integration returning local taxonomy reference records.
"""

import os
import sys
import unittest
import pandas as pd
from sqlalchemy import create_engine, select, func
from sqlalchemy.orm import sessionmaker

# Ensure backend directory is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.database.database import Base
from app.models.taxonomy_reference import TaxonomyReference
from app.taxonomy.reference_loader import (
    load_and_standardize_reference_data,
    import_taxonomy_reference,
    lookup_reference_by_name,
    lookup_reference_by_aphia_id,
    get_taxonomy_reference_cache,
)
from app.taxonomy.worms_verifier import WoRMSVerifier
from app.services.processing_pipeline import DataProcessingPipeline
from app.services.marine_query_service import MarineQueryService


class TestTaxonomyReferenceIntegration(unittest.TestCase):
    """Test suite for local taxonomy reference dataset and integration."""

    @classmethod
    def setUpClass(cls):
        # Create an in-memory SQLite database for isolated testing
        cls.engine = create_engine("sqlite:///:memory:", echo=False)
        Base.metadata.create_all(cls.engine)
        cls.Session = sessionmaker(bind=cls.engine)

    def setUp(self):
        self.session = self.Session()

    def tearDown(self):
        self.session.rollback()
        self.session.close()

    def test_01_load_and_standardize_reference_data(self):
        """Verify reference CSV parses correctly with standardized columns AphiaID and ScientificName."""
        records = load_and_standardize_reference_data()

        self.assertGreater(len(records), 0)
        self.assertEqual(len(records), 198)

        # Verify standardized keys
        for rec in records:
            self.assertIn("AphiaID", rec)
            self.assertIn("ScientificName", rec)
            self.assertIsInstance(rec["AphiaID"], int)
            self.assertIsInstance(rec["ScientificName"], str)
            self.assertTrue(len(rec["ScientificName"]) > 0)

        # Verify unique AphiaIDs count
        unique_ids = {r["AphiaID"] for r in records}
        self.assertEqual(len(unique_ids), 196)

    def test_02_idempotent_database_import(self):
        """Verify importing reference dataset into database is idempotent and does not create duplicates."""
        # Initial import
        res1 = import_taxonomy_reference(self.session)
        self.assertEqual(res1["records_imported"], 198)
        self.assertEqual(res1["duplicates_skipped"], 0)
        self.assertEqual(res1["total_records"], 198)
        self.assertEqual(res1["unique_aphia_ids"], 196)
        self.assertEqual(res1["table_name"], "taxonomy_references")

        # Second import (must skip all duplicates)
        res2 = import_taxonomy_reference(self.session)
        self.assertEqual(res2["records_imported"], 0)
        self.assertEqual(res2["duplicates_skipped"], 198)
        self.assertEqual(res2["total_records"], 198)
        self.assertEqual(res2["unique_aphia_ids"], 196)

    def test_03_lookup_functions(self):
        """Verify exact AphiaID and case-insensitive name lookups."""
        # Ensure data is present
        import_taxonomy_reference(self.session)

        # Case-insensitive name lookup
        ref = lookup_reference_by_name(self.session, "ostichthys acanthorhinus")
        self.assertIsNotNone(ref)
        self.assertEqual(ref.aphia_id, 217936)
        self.assertEqual(ref.AphiaID, 217936)
        self.assertEqual(ref.ScientificName, "Ostichthys acanthorhinus")

        # Shared AphiaID lookup
        shared = lookup_reference_by_aphia_id(self.session, 217936)
        names = {r.scientific_name for r in shared}
        self.assertIn("Ostichthys acanthorhinus", names)
        self.assertIn("Ostichthys acanthurhinus", names)

    def test_04_worms_verifier_uses_local_reference(self):
        """Verify WoRMSVerifier validates species against local reference dataset without network call."""
        verifier = WoRMSVerifier(use_local_reference=True)

        res = verifier.verify_species_name("Ostichthys acanthorhinus")
        self.assertEqual(res["verification_status"], "VERIFIED")
        self.assertEqual(res["aphia_id"], 217936)
        self.assertEqual(res["match_type"], "exact_local_reference")

        res_variant = verifier.verify_species_name("Ostichthys acanthurhinus")
        self.assertEqual(res_variant["verification_status"], "VERIFIED")
        self.assertEqual(res_variant["aphia_id"], 217936)

    def test_05_entity_resolution_with_taxonomy_reference(self):
        """Verify DataProcessingPipeline uses local taxonomy reference to resolve entity matches."""
        # ostichthys pair: same AphiaID 217936 -> MATCH
        # pterygotrigla pair: different AphiaIDs (401103 vs 277041) -> NEEDS_TAXONOMY_VERIFICATION
        df = pd.DataFrame({
            "scientific_name": [
                "Ostichthys acanthorhinus",
                "Ostichthys acanthurhinus",
                "Pterygotrigla hemistica",
                "Pterygotrigla hemisticta",
            ]
        })

        pipeline = DataProcessingPipeline(candidate_similarity_cutoff=0.60)
        result = pipeline.process(df, filename="test_taxonomy_eval.csv")

        self.assertEqual(result.unique_entity_count, 4)

        # Find Ostichthys match
        ostichthys_match = next(
            (m for m in result.candidate_matches
             if "Ostichthys acanthorhinus" in (m["entity_1"], m["entity_2"])
             and "Ostichthys acanthurhinus" in (m["entity_1"], m["entity_2"])),
            None
        )
        self.assertIsNotNone(ostichthys_match)
        self.assertEqual(ostichthys_match["decision"], "MATCH")
        self.assertEqual(ostichthys_match["taxonomy_status"], "SAME")

        # Find Pterygotrigla match
        ptery_match = next(
            (m for m in result.candidate_matches
             if "Pterygotrigla hemistica" in (m["entity_1"], m["entity_2"])
             and "Pterygotrigla hemisticta" in (m["entity_1"], m["entity_2"])),
            None
        )
        self.assertIsNotNone(ptery_match)
        self.assertEqual(ptery_match["decision"], "NEEDS_TAXONOMY_VERIFICATION")
        self.assertEqual(ptery_match["taxonomy_status"], "CONFLICTING")

    def test_06_unified_search_includes_taxonomy_reference(self):
        """Verify MarineQueryService.unified_search queries and returns taxonomy references."""
        import_taxonomy_reference(self.session)
        service = MarineQueryService()

        # Search by scientific name
        results, total = service.unified_search(self.session, query="Ostichthys")
        self.assertGreater(total, 0)
        found_ref = any(r.get("entity_type") == "taxonomy_reference" for r in results)
        self.assertTrue(found_ref)

        # Search by AphiaID
        results_id, total_id = service.unified_search(self.session, query="217936")
        self.assertGreater(total_id, 0)
        aphia_matches = [r for r in results_id if r.get("taxon_id") == "217936"]
        self.assertGreater(len(aphia_matches), 0)


if __name__ == "__main__":
    unittest.main()
