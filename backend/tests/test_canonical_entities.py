"""Unit and integration tests for Canonical Marine Entity registration, reuse, and observation linking.

Tests:
1. get_or_create_marine_entities creates new entities for novel species.
2. get_or_create_marine_entities reuses existing entities (case-insensitive & whitespace tolerant).
3. get_or_create_marine_entities enriches missing taxon_id via taxonomy_references lookup.
4. persist_processing_result links all biodiversity observations to canonical entity_id.
5. persist_processing_result maps MATCH variants to canonical species without duplicating entities.
6. backfill_canonical_entities links unlinked records idempotently.
"""

import os
import sys

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

import unittest
import pandas as pd
from sqlalchemy import create_engine, select, func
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
    EntityMatch,
    TaxonomyReference,
)
from app.services.database_persistence import DatabasePersistenceService
from app.services.processing_pipeline import ProcessingResult
from app.entity_resolution.resolver import DECISION_MATCH, DECISION_LIKELY_DIFFERENT


class TestCanonicalEntities(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls.engine = create_engine(
            "sqlite:///:memory:",
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.Session = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)
        cls.service = DatabasePersistenceService()

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        Base.metadata.create_all(bind=self.engine)

    def tearDown(self):
        Base.metadata.drop_all(bind=self.engine)

    def test_01_creation_and_reuse(self):
        """1. Novel species create entities; existing species are reused case-insensitively."""
        session = self.Session()
        try:
            # Seed a taxonomy reference
            ref = TaxonomyReference(aphia_id=126487, scientific_name="Gadus morhua")
            session.add(ref)
            session.commit()

            # Pass list of species names
            names = ["Gadus morhua", "Epinephelus coioides"]
            mapping = self.service.get_or_create_marine_entities(session, names, source_name="Test")
            session.commit()

            self.assertIn("Gadus morhua", mapping)
            self.assertIn("Epinephelus coioides", mapping)

            # Gadus morhua should have gotten AphiaID 126487 from taxonomy reference lookup
            gadus_entity = mapping["Gadus morhua"]
            self.assertIsNotNone(gadus_entity)
            self.assertEqual(gadus_entity.taxon_id, "126487")

            # Second call with variations: "gadus morhua" (lowercase), "  Epinephelus coioides  "
            mapping2 = self.service.get_or_create_marine_entities(
                session, ["gadus morhua", "  Epinephelus coioides  "], source_name="Test2"
            )
            session.commit()

            # Verify same entity IDs were returned, no duplicates created
            self.assertEqual(mapping2["gadus morhua"].id, mapping["Gadus morhua"].id)
            self.assertEqual(mapping2["  Epinephelus coioides  "].id, mapping["Epinephelus coioides"].id)

            total_entities = session.execute(select(func.count(MarineEntity.id))).scalar_one()
            self.assertEqual(total_entities, 2)
        finally:
            session.close()

    def test_02_persist_processing_result_links_observations(self):
        """2. Ingestion persists observations with valid entity_id linked to canonical entity."""
        session = self.Session()
        try:
            df = pd.DataFrame([
                {
                    "scientific_name": "Sphyraena barracuda",
                    "taxon_id": "218386",
                    "locality": "Goa coast",
                    "latitude": 15.3,
                    "longitude": 73.8,
                },
                {
                    "scientific_name": "Sphyraena barracuda",
                    "taxon_id": "218386",
                    "locality": "Kochi coast",
                    "latitude": 9.9,
                    "longitude": 76.2,
                },
                {
                    "scientific_name": "Thunnus albacares",
                    "taxon_id": "127027",
                    "locality": "Lakshadweep",
                    "latitude": 10.5,
                    "longitude": 72.6,
                },
            ])

            match_results = [
                {
                    "entity_1": "Sphyraena barracuda",
                    "entity_2": "Sphyraena barracuda",
                    "bert_score": 1.0,
                    "fuzzy_score": 100.0,
                    "combined_score": 1.0,
                    "decision": DECISION_MATCH,
                    "confidence_score": 1.0,
                }
            ]

            ds = Dataset(
                dataset_name="Pelagic Fish Survey",
                source="CMFRI",
                data_type="biodiversity",
                file_name="pelagic.csv",
                row_count=3,
                column_count=5,
            )
            session.add(ds)
            session.flush()

            proc_result = ProcessingResult(
                dataset_metadata={"file_name": "pelagic.csv", "num_rows": 3, "num_cols": 5},
                standardized_columns=list(df.columns),
                entity_field="scientific_name",
                entity_type="species",
                unique_entity_count=2,
                candidate_matches=match_results,
                resolved_matches=match_results,
                review_items=[],
                data_quality_summary={},
                processing_summary={"profile": "biodiversity", "entity_resolution_status": "APPLICABLE"},
                standardized_df=df,
            )

            res = self.service.persist_processing_result(
                session=session,
                dataset=ds,
                result=proc_result,
                source_name="CMFRI",
            )
            session.commit()
            ds_id = ds.id

            # Verify canonical entities
            entities = session.execute(select(MarineEntity)).scalars().all()
            entity_names = {e.canonical_name: e.id for e in entities}
            self.assertEqual(len(entities), 2)
            self.assertIn("Sphyraena barracuda", entity_names)
            self.assertIn("Thunnus albacares", entity_names)

            # Verify observations are linked
            obs = session.execute(
                select(BiodiversityObservation).where(BiodiversityObservation.dataset_id == ds_id)
            ).scalars().all()
            self.assertEqual(len(obs), 3)

            for o in obs:
                self.assertIsNotNone(o.entity_id)
                if o.species_name == "Sphyraena barracuda":
                    self.assertEqual(o.entity_id, entity_names["Sphyraena barracuda"])
                elif o.species_name == "Thunnus albacares":
                    self.assertEqual(o.entity_id, entity_names["Thunnus albacares"])

            # Verify entity matches were persisted and linked to entity IDs
            matches = session.execute(select(EntityMatch)).scalars().all()
            self.assertEqual(len(matches), 1)
            self.assertEqual(matches[0].entity_1_id, entity_names["Sphyraena barracuda"])
            self.assertEqual(matches[0].entity_2_id, entity_names["Sphyraena barracuda"])
        finally:
            session.close()

    def test_03_backfill_canonical_entities(self):
        """3. backfill_canonical_entities links previously unlinked observations idempotently."""
        session = self.Session()
        try:
            # Create a dataset and unlinked observations
            ds = Dataset(dataset_name="Legacy Dataset", source="Legacy", data_type="biodiversity")
            session.add(ds)
            session.flush()

            b1 = BiodiversityObservation(dataset_id=ds.id, species_name="Rachycentron canadum", entity_id=None)
            b2 = BiodiversityObservation(dataset_id=ds.id, species_name="Rachycentron canadum", entity_id=None)
            b3 = BiodiversityObservation(dataset_id=ds.id, species_name=None, entity_id=None)  # No species
            session.add_all([b1, b2, b3])

            # Seed a match record
            m = EntityMatch(
                entity_1_name="Rachycentron canadum",
                entity_2_name="Rachycentron canadum",
                combined_score=1.0,
                decision=DECISION_MATCH,
            )
            session.add(m)
            session.commit()

            # Run backfill
            stats1 = self.service.backfill_canonical_entities(session)

            self.assertEqual(stats1["entities_created"], 1)
            self.assertEqual(stats1["observations_linked"], 2)
            self.assertEqual(stats1["unlinked_remaining"], 1)

            # Verify observations are linked
            session.refresh(b1)
            session.refresh(b2)
            session.refresh(b3)
            self.assertIsNotNone(b1.entity_id)
            self.assertEqual(b1.entity_id, b2.entity_id)
            self.assertIsNone(b3.entity_id)

            # Verify entity_match is linked
            session.refresh(m)
            self.assertEqual(m.entity_1_id, b1.entity_id)
            self.assertEqual(m.entity_2_id, b1.entity_id)

            # Re-running backfill is idempotent: 0 new entities, 0 new links
            stats2 = self.service.backfill_canonical_entities(session)

            self.assertEqual(stats2["entities_created"], 0)
            self.assertEqual(stats2["observations_linked"], 0)
            self.assertEqual(stats2["unlinked_remaining"], 1)
        finally:
            session.close()


if __name__ == "__main__":
    unittest.main()
