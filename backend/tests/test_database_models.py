"""Unit tests for the PostgreSQL/SQLAlchemy database models and relationships.

Uses SQLite in-memory for fast, isolated unit testing without requiring a live PostgreSQL server.
Tests:
1. Model imports
2. In-memory table creation for all 5 core tables
3. Dataset insertion and provenance tracking
4. OceanObservation referencing Dataset (preserving negative values, verifying no longitude)
5. BiodiversityObservation referencing Dataset
6. MarineEntity insertion
7. BiodiversityObservation referencing MarineEntity
8. BiodiversityObservation entity_id nullability
9. EntityMatch storing AI evidence (BERT, fuzzy, combined, taxonomy, confidence)
10. Bidirectional relationships and cascade behavior
"""

import os
import sys
import unittest
from datetime import datetime
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.db.base import Base
from app.database import create_tables, drop_tables
from app.models import (
    Dataset,
    OceanObservation,
    BiodiversityObservation,
    MarineEntity,
    EntityMatch,
)


class TestDatabaseModels(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Configure SQLite in-memory database for unit tests
        cls.engine = create_engine("sqlite:///:memory:", echo=False)
        cls.Session = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        # Create fresh tables before each test
        Base.metadata.create_all(bind=self.engine)
        self.session = self.Session()

    def tearDown(self):
        self.session.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_01_models_import_and_metadata(self):
        """Verify that all five models import cleanly and have correct table names."""
        self.assertEqual(Dataset.__tablename__, "datasets")
        self.assertEqual(OceanObservation.__tablename__, "ocean_observations")
        self.assertEqual(BiodiversityObservation.__tablename__, "biodiversity_observations")
        self.assertEqual(MarineEntity.__tablename__, "marine_entities")
        self.assertEqual(EntityMatch.__tablename__, "entity_matches")

    def test_02_tables_created_in_database(self):
        """Verify that all 5 tables are registered and created in the database schema."""
        table_names = list(Base.metadata.tables.keys())
        expected = [
            "datasets",
            "ocean_observations",
            "biodiversity_observations",
            "marine_entities",
            "entity_matches",
        ]
        for tbl in expected:
            self.assertIn(tbl, table_names)

    def test_03_dataset_insertion(self):
        """Verify Dataset creation and provenance metadata persistence."""
        ds = Dataset(
            dataset_name="CalCOFI Hydrographic Survey 2023",
            source="CalCOFI",
            data_type="oceanographic",
            file_name="calcofi_2023.csv",
            file_type="csv",
            row_count=5000,
            column_count=13,
            processing_status="completed",
        )
        self.session.add(ds)
        self.session.commit()

        retrieved = self.session.query(Dataset).filter_by(id=ds.id).first()
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.dataset_name, "CalCOFI Hydrographic Survey 2023")
        self.assertEqual(retrieved.data_type, "oceanographic")
        self.assertEqual(retrieved.row_count, 5000)
        self.assertEqual(retrieved.processing_status, "completed")
        self.assertIsInstance(retrieved.uploaded_at, datetime)

    def test_04_ocean_observation_references_dataset(self):
        """Verify OceanObservation links to Dataset, preserves negative scientific values,
        and verifies that longitude is NOT present.
        """
        ds = Dataset(
            dataset_name="Southern Ocean Station Line",
            source="NOAA",
            data_type="oceanographic",
            row_count=1,
            column_count=13,
        )
        self.session.add(ds)
        self.session.commit()

        obs = OceanObservation(
            dataset_id=ds.id,
            station_id="ST_042",
            event_date="2022-08-14",
            quarter=3,
            latitude=-62.5,
            depth_m=125.0,
            marine_zone="Epipelagic",
            temperature_c=-1.8,   # Sub-zero marine temperature preserved
            nitrate_um=-0.04,     # Negative sensor reading preserved
            phosphate_um=1.2,
            silicate_um=18.5,
            nitrite_um=0.01,
            salinity=34.15,
            oxygen_ml_l=6.8,
        )
        self.session.add(obs)
        self.session.commit()

        # Verify no longitude column exists on the model
        self.assertFalse(hasattr(OceanObservation, "longitude"))

        # Query back and verify link and scientific preservation
        retrieved_obs = self.session.query(OceanObservation).filter_by(id=obs.id).first()
        self.assertIsNotNone(retrieved_obs)
        self.assertEqual(retrieved_obs.temperature_c, -1.8)
        self.assertEqual(retrieved_obs.nitrate_um, -0.04)
        self.assertEqual(retrieved_obs.quarter, 3)
        self.assertEqual(retrieved_obs.dataset.dataset_name, "Southern Ocean Station Line")
        self.assertIn(obs, ds.ocean_observations)

    def test_05_biodiversity_observation_references_dataset(self):
        """Verify BiodiversityObservation links to parent Dataset."""
        ds = Dataset(
            dataset_name="NBFGR Marine Specimen Catalog",
            source="NBFGR",
            data_type="fisheries",
            row_count=1,
            column_count=20,
        )
        self.session.add(ds)
        self.session.commit()

        bio_obs = BiodiversityObservation(
            dataset_id=ds.id,
            record_id="NBFGR_SPEC_901",
            owner_institution_code="NBFGR",
            basis_of_record="PreservedSpecimen",
            species_name="Gadus morhua",
            taxon_id="urn:lsid:marinespecies.org:taxname:126436",
            latitude=70.5,
            longitude=22.1,
            min_depth_m=20.0,
            max_depth_m=80.0,
        )
        self.session.add(bio_obs)
        self.session.commit()

        retrieved = self.session.query(BiodiversityObservation).filter_by(id=bio_obs.id).first()
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.species_name, "Gadus morhua")
        self.assertEqual(retrieved.dataset.id, ds.id)
        self.assertIn(bio_obs, ds.biodiversity_observations)

    def test_06_marine_entity_insertion(self):
        """Verify MarineEntity creation and attributes."""
        entity = MarineEntity(
            canonical_name="Ostichthys acanthorhinus",
            entity_type="species",
            taxon_id="urn:lsid:marinespecies.org:taxname:217936",
            source_name="WoRMS",
        )
        self.session.add(entity)
        self.session.commit()

        retrieved = self.session.query(MarineEntity).filter_by(id=entity.id).first()
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.canonical_name, "Ostichthys acanthorhinus")
        self.assertEqual(retrieved.entity_type, "species")
        self.assertEqual(retrieved.taxon_id, "urn:lsid:marinespecies.org:taxname:217936")
        self.assertIsInstance(retrieved.created_at, datetime)

    def test_07_biodiversity_observation_references_marine_entity(self):
        """Verify BiodiversityObservation links to a resolved MarineEntity."""
        ds = Dataset(dataset_name="Catch Survey", data_type="fisheries")
        entity = MarineEntity(
            canonical_name="Ostichthys acanthorhinus",
            taxon_id="urn:lsid:marinespecies.org:taxname:217936",
        )
        self.session.add_all([ds, entity])
        self.session.commit()

        obs = BiodiversityObservation(
            dataset_id=ds.id,
            entity_id=entity.id,
            species_name="Ostichthys acanthurhinus",  # Orthographic variant in raw record
            record_id="REC_55",
        )
        self.session.add(obs)
        self.session.commit()

        retrieved_obs = self.session.query(BiodiversityObservation).filter_by(id=obs.id).first()
        self.assertEqual(retrieved_obs.entity.canonical_name, "Ostichthys acanthorhinus")
        self.assertIn(obs, entity.biodiversity_observations)

    def test_08_biodiversity_observation_entity_id_nullable(self):
        """Verify entity_id can remain NULL for unlinked/unresolved observations."""
        ds = Dataset(dataset_name="Unresolved Landing Data", data_type="fisheries")
        self.session.add(ds)
        self.session.commit()

        obs = BiodiversityObservation(
            dataset_id=ds.id,
            entity_id=None,  # Explicitly unresolved
            species_name="Unidentified Teleost sp.",
            record_id="RAW_999",
        )
        self.session.add(obs)
        self.session.commit()

        retrieved = self.session.query(BiodiversityObservation).filter_by(id=obs.id).first()
        self.assertIsNone(retrieved.entity_id)
        self.assertIsNone(retrieved.entity)

    def test_09_entity_match_stores_ai_evidence(self):
        """Verify EntityMatch stores AI matching evidence (BERT, fuzzy, combined, taxonomy, confidence)."""
        e1 = MarineEntity(canonical_name="Pterygotrigla hemisticta", taxon_id="urn:111")
        e2 = MarineEntity(canonical_name="Pterygotrigla hemistica", taxon_id="urn:222")
        self.session.add_all([e1, e2])
        self.session.commit()

        match = EntityMatch(
            entity_1_name="Pterygotrigla hemisticta",
            entity_2_name="Pterygotrigla hemistica",
            entity_1_id=e1.id,
            entity_2_id=e2.id,
            bert_score=0.980514,
            fuzzy_score=0.978723,
            combined_score=0.979977,
            taxonomy_status="CONFLICTING",
            decision="NEEDS_TAXONOMY_VERIFICATION",
            confidence_score=0.587986,  # Empirical evidence score
        )
        self.session.add(match)
        self.session.commit()

        retrieved = self.session.query(EntityMatch).filter_by(id=match.id).first()
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.decision, "NEEDS_TAXONOMY_VERIFICATION")
        self.assertEqual(retrieved.taxonomy_status, "CONFLICTING")
        self.assertAlmostEqual(retrieved.bert_score, 0.980514, places=5)
        self.assertAlmostEqual(retrieved.fuzzy_score, 0.978723, places=5)
        self.assertAlmostEqual(retrieved.combined_score, 0.979977, places=5)
        self.assertEqual(retrieved.entity_1.canonical_name, "Pterygotrigla hemisticta")
        self.assertEqual(retrieved.entity_2.canonical_name, "Pterygotrigla hemistica")

    def test_10_relationships_and_cascades(self):
        """Verify cascade deletion from Dataset to observation tables."""
        ds = Dataset(dataset_name="Temporary Cruise", data_type="mixed")
        self.session.add(ds)
        self.session.commit()

        ocean_obs = OceanObservation(dataset_id=ds.id, station_id="S1")
        bio_obs = BiodiversityObservation(dataset_id=ds.id, species_name="Fish A")
        self.session.add_all([ocean_obs, bio_obs])
        self.session.commit()

        ds_id = ds.id
        self.assertEqual(self.session.query(OceanObservation).filter_by(dataset_id=ds_id).count(), 1)
        self.assertEqual(self.session.query(BiodiversityObservation).filter_by(dataset_id=ds_id).count(), 1)

        # Delete parent dataset
        self.session.delete(ds)
        self.session.commit()

        # Observations should be deleted via cascade
        self.assertEqual(self.session.query(OceanObservation).filter_by(dataset_id=ds_id).count(), 0)
        self.assertEqual(self.session.query(BiodiversityObservation).filter_by(dataset_id=ds_id).count(), 0)


if __name__ == "__main__":
    unittest.main()
