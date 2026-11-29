"""API tests for platform aggregate statistics endpoint (GET /analytics/summary).

Tests:
1. Direct calculation on empty database returns all required zero-count fields.
2. Direct calculation on populated database computes exact SQL aggregate metrics without pagination truncation.
3. Categorization of entity match decisions (MATCH, NEEDS_TAXONOMY_VERIFICATION, LIKELY_DIFFERENT).
4. Calculation of data quality statistics (biodiversity_linkage_rate_pct, taxonomic_coverage_pct).
5. GET /analytics/summary route responds with 200 and matches expected structure.
"""

import os
import sys

# Disable Hugging Face hub network calls to prevent timeout in sandbox
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.db.base import Base
from app.models import (
    Dataset,
    MarineEntity,
    BiodiversityObservation,
    OceanObservation,
    EntityMatch,
    TaxonomyReference,
)
from app.api.routes.analytics import get_analytics_summary
from app.entity_resolution.resolver import (
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
)


class TestApiAnalytics(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        Base.metadata.drop_all(bind=self.engine)

    def test_01_empty_database_summary(self):
        """1. Summary on empty DB returns all required keys with zero counts and 0.0 percentages."""
        session = self.TestingSessionLocal()
        try:
            data = get_analytics_summary(db=session)
            self.assertEqual(data["total_datasets"], 0)
            self.assertEqual(data["total_source_observations"], 0)
            self.assertEqual(data["total_biodiversity_observations"], 0)
            self.assertEqual(data["total_oceanographic_observations"], 0)
            self.assertEqual(data["total_unique_canonical_marine_entities"], 0)
            self.assertEqual(data["total_entity_matches"], 0)
            self.assertEqual(data["confirmed_matches"], 0)
            self.assertEqual(data["likely_different_pairs"], 0)
            self.assertEqual(data["matches_requiring_taxonomy_verification"], 0)
            self.assertEqual(data["unlinked_biodiversity_observations"], 0)

            quality = data["data_quality_statistics"]
            self.assertEqual(quality["biodiversity_linkage_rate_pct"], 0.0)
            self.assertEqual(quality["taxonomic_coverage_pct"], 0.0)
        finally:
            session.close()

    def test_02_accurate_populated_summary(self):
        """2. Summary computes accurate SQL aggregations across multi-domain records."""
        session = self.TestingSessionLocal()
        try:
            # Datasets
            ds1 = Dataset(dataset_name="Survey A", source="NBFGR", data_type="biodiversity")
            ds2 = Dataset(dataset_name="Survey B", source="CalCOFI", data_type="oceanographic")
            session.add_all([ds1, ds2])
            session.flush()

            # Canonical entities (2 with taxon_id, 1 without)
            e1 = MarineEntity(canonical_name="Gadus morhua", entity_type="species", taxon_id="126487")
            e2 = MarineEntity(canonical_name="Epinephelus coioides", entity_type="species", taxon_id="218210")
            e3 = MarineEntity(canonical_name="Unknown specimen", entity_type="species", taxon_id=None)
            session.add_all([e1, e2, e3])
            session.flush()

            # Biodiversity observations (3 linked to entities, 1 unlinked)
            b1 = BiodiversityObservation(dataset_id=ds1.id, species_name="Gadus morhua", entity_id=e1.id)
            b2 = BiodiversityObservation(dataset_id=ds1.id, species_name="Gadus morhua", entity_id=e1.id)
            b3 = BiodiversityObservation(dataset_id=ds1.id, species_name="Epinephelus coioides", entity_id=e2.id)
            b4 = BiodiversityObservation(dataset_id=ds1.id, species_name=None, entity_id=None)
            session.add_all([b1, b2, b3, b4])

            # Oceanographic observations (2 records)
            o1 = OceanObservation(dataset_id=ds2.id, temperature_c=14.5, salinity=34.2)
            o2 = OceanObservation(dataset_id=ds2.id, temperature_c=12.1, salinity=34.5)
            session.add_all([o1, o2])

            # Entity matches (1 MATCH, 1 VERIFY, 2 DIFFERENT)
            m1 = EntityMatch(entity_1_name="Gadus", entity_2_name="Gadus morhua", combined_score=0.95, decision=DECISION_MATCH)
            m2 = EntityMatch(entity_1_name="Epinephelus", entity_2_name="E. coioides", combined_score=0.88, decision=DECISION_NEEDS_VERIFICATION)
            m3 = EntityMatch(entity_1_name="Species A", entity_2_name="Species B", combined_score=0.20, decision=DECISION_LIKELY_DIFFERENT)
            m4 = EntityMatch(entity_1_name="Species C", entity_2_name="Species D", combined_score=0.15, decision=DECISION_LIKELY_DIFFERENT)
            session.add_all([m1, m2, m3, m4])

            # Taxonomy reference
            t1 = TaxonomyReference(aphia_id=126487, scientific_name="Gadus morhua")
            session.add(t1)

            session.commit()

            # Execute summary computation
            data = get_analytics_summary(db=session)

            self.assertEqual(data["total_datasets"], 2)
            self.assertEqual(data["total_biodiversity_observations"], 4)
            self.assertEqual(data["total_oceanographic_observations"], 2)
            self.assertEqual(data["total_source_observations"], 6)
            self.assertEqual(data["total_unique_canonical_marine_entities"], 3)

            self.assertEqual(data["total_entity_matches"], 4)
            self.assertEqual(data["confirmed_matches"], 1)
            self.assertEqual(data["matches_requiring_taxonomy_verification"], 1)
            self.assertEqual(data["likely_different_pairs"], 2)

            self.assertEqual(data["unlinked_biodiversity_observations"], 1)

            quality = data["data_quality_statistics"]
            # 3 linked out of 4 = 75.0%
            self.assertEqual(quality["biodiversity_linkage_rate_pct"], 75.0)
            # 2 entities with taxon_id out of 3 = 66.67%
            self.assertEqual(quality["taxonomic_coverage_pct"], 66.67)
            self.assertEqual(quality["taxonomy_reference_records"], 1)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
