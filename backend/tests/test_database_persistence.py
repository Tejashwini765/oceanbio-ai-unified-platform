"""Unit tests for database persistence and processing integration layer.

Verifies:
1. Dataset metadata persisted with state tracking (UPLOADED, PROCESSING, COMPLETED, FAILED).
2. Oceanographic rows persisted with proper foreign keys.
3. No longitude column or value exists for ocean observations.
4. Raw negative scientific values (sub-zero temperatures, negative nutrient sensor offsets) preserved.
5. Biodiversity observations persisted correctly.
6. MarineEntity records created for canonical entities.
7. MarineEntity reused rather than duplicated.
8. Resolved biodiversity observations receive proper foreign key entity_id.
9. Unresolved/review observations strictly keep entity_id = NULL.
10. EntityMatch AI evidence (BERT, fuzzy, combined, taxonomy status, decision, confidence) persisted.
11. Processing failure causes transaction rollback without orphan records.
12. End-to-end processing & persistence of synthetic oceanographic dataset.
13. End-to-end processing & persistence of synthetic biodiversity dataset with local/mock taxonomy.
"""

import os
import sys
import io
import unittest
from unittest.mock import MagicMock, patch
import pandas as pd
import numpy as np
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.db.base import Base
from app.models import (
    Dataset,
    OceanObservation,
    BiodiversityObservation,
    MarineEntity,
    EntityMatch,
)
from app.services.dataset_ingestion import DatasetIngestionService, IngestionResult
from app.services.schema_standardizer import SchemaStandardizer
from app.services.processing_pipeline import DataProcessingPipeline, ProcessingResult
from app.services.database_persistence import DatabasePersistenceService
from app.services.data_ingestion_service import DataIngestionService
from app.entity_resolution.resolver import (
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
)


class TestDatabasePersistence(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Configure SQLite in-memory database
        cls.engine = create_engine("sqlite:///:memory:", echo=False)
        cls.Session = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        # Create fresh tables before each test
        Base.metadata.create_all(bind=self.engine)
        self.session = self.Session()
        self.persistence_service = DatabasePersistenceService(batch_size=100)

    def tearDown(self):
        self.session.close()
        Base.metadata.drop_all(bind=self.engine)

    def test_01_dataset_metadata_persisted(self):
        """1. Verify dataset metadata and status transitions are persisted correctly."""
        metadata = {
            "filename": "calcofi_1949_sample.csv",
            "file_type": "csv",
            "num_rows": 150,
            "num_cols": 12,
            "file_size_bytes": 10240,
        }
        dataset = self.persistence_service.create_dataset_record(
            session=self.session,
            metadata=metadata,
            dataset_name="CalCOFI Hydrographic Survey",
            source="CalCOFI",
            data_type="oceanographic",
            processing_status="PROCESSING",
        )
        self.session.commit()

        # Query back
        saved = self.session.execute(
            select(Dataset).where(Dataset.id == dataset.id)
        ).scalar_one()

        self.assertIsNotNone(saved.id)
        self.assertEqual(saved.dataset_name, "CalCOFI Hydrographic Survey")
        self.assertEqual(saved.file_name, "calcofi_1949_sample.csv")
        self.assertEqual(saved.file_type, "csv")
        self.assertEqual(saved.row_count, 150)
        self.assertEqual(saved.column_count, 12)
        self.assertEqual(saved.processing_status, "PROCESSING")

        # Test status transitions
        saved.processing_status = "COMPLETED"
        self.session.commit()
        refreshed = self.session.execute(
            select(Dataset).where(Dataset.id == dataset.id)
        ).scalar_one()
        self.assertEqual(refreshed.processing_status, "COMPLETED")

        saved.processing_status = "FAILED"
        self.session.commit()
        refreshed = self.session.execute(
            select(Dataset).where(Dataset.id == dataset.id)
        ).scalar_one()
        self.assertEqual(refreshed.processing_status, "FAILED")

    def test_02_oceanographic_rows_persisted(self):
        """2. Verify oceanographic rows are batch inserted and linked to dataset."""
        dataset = Dataset(
            dataset_name="Ocean Survey",
            file_name="ocean.csv",
            file_type="csv",
            row_count=2,
            column_count=5,
            processing_status="PROCESSING",
        )
        self.session.add(dataset)
        self.session.flush()

        ocean_df = pd.DataFrame({
            "station_id": ["080.0 050.0", "080.0 055.0"],
            "event_date": ["2020-03-01", "2020-03-02"],
            "latitude": [32.5, 32.6],
            "depth_m": [10.0, 50.0],
            "temperature_c": [15.2, 11.4],
            "salinity": [33.4, 33.8],
            "oxygen_ml_l": [5.6, 4.2],
        })

        count = self.persistence_service.persist_ocean_observations(
            session=self.session,
            dataset_id=dataset.id,
            df=ocean_df,
        )
        self.session.commit()

        self.assertEqual(count, 2)
        observations = self.session.execute(
            select(OceanObservation).where(OceanObservation.dataset_id == dataset.id)
        ).scalars().all()
        self.assertEqual(len(observations), 2)
        self.assertEqual(observations[0].station_id, "080.0 050.0")
        self.assertEqual(observations[0].temperature_c, 15.2)
        self.assertEqual(observations[1].salinity, 33.8)

    def test_03_no_longitude_in_ocean_observations(self):
        """3. Confirm no longitude column exists in OceanObservation model or table."""
        col_names = [col.name for col in OceanObservation.__table__.columns]
        self.assertNotIn("longitude", col_names)
        self.assertNotIn("lon", col_names)
        self.assertNotIn("dec_lon", col_names)
        self.assertNotIn("lon_deg", col_names)

        # Confirm model object has no longitude attribute
        obs = OceanObservation(dataset_id=1, station_id="STA-1", latitude=24.5)
        self.assertFalse(hasattr(obs, "longitude"))

    def test_04_negative_scientific_values_preserved(self):
        """4. Verify raw sub-zero temperatures and negative nutrient sensor offsets are preserved."""
        dataset = Dataset(
            dataset_name="Sub-Zero Survey",
            file_name="arctic.csv",
            file_type="csv",
            row_count=2,
            column_count=4,
            processing_status="PROCESSING",
        )
        self.session.add(dataset)
        self.session.flush()

        df_negatives = pd.DataFrame({
            "station_id": ["ARC-01", "ARC-02"],
            "latitude": [75.2, 75.4],
            "temperature_c": [-1.85, -0.42],  # Sub-zero temperatures
            "nitrate_um": [-0.04, -0.01],     # Negative sensor offsets
            "nitrite_um": [-0.02, 0.05],
        })

        self.persistence_service.persist_ocean_observations(
            session=self.session,
            dataset_id=dataset.id,
            df=df_negatives,
        )
        self.session.commit()

        rows = self.session.execute(
            select(OceanObservation).where(OceanObservation.dataset_id == dataset.id)
        ).scalars().all()

        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(rows[0].temperature_c, -1.85, places=2)
        self.assertAlmostEqual(rows[0].nitrate_um, -0.04, places=2)
        self.assertAlmostEqual(rows[0].nitrite_um, -0.02, places=2)
        self.assertAlmostEqual(rows[1].temperature_c, -0.42, places=2)

    def test_05_biodiversity_observations_persisted(self):
        """5. Verify biodiversity observation attributes are persisted."""
        dataset = Dataset(
            dataset_name="Biodiversity Survey",
            file_name="bio.csv",
            file_type="csv",
            row_count=1,
            column_count=6,
            processing_status="PROCESSING",
        )
        self.session.add(dataset)
        self.session.flush()

        bio_df = pd.DataFrame({
            "occurrence_id": ["OCC-001"],
            "species_name": ["Gadus morhua"],
            "latitude": [55.0],
            "longitude": [12.0],
            "basis_of_record": ["PreservedSpecimen"],
            "locality": ["North Sea"],
        })

        count = self.persistence_service.persist_biodiversity_observations(
            session=self.session,
            dataset_id=dataset.id,
            df=bio_df,
        )
        self.session.commit()

        self.assertEqual(count, 1)
        obs = self.session.execute(
            select(BiodiversityObservation).where(BiodiversityObservation.dataset_id == dataset.id)
        ).scalar_one()

        self.assertEqual(obs.occurrence_id, "OCC-001")
        self.assertEqual(obs.species_name, "Gadus morhua")
        self.assertEqual(obs.latitude, 55.0)
        self.assertEqual(obs.longitude, 12.0)
        self.assertEqual(obs.locality, "North Sea")

    def test_06_marine_entity_records_created(self):
        """6. Verify canonical MarineEntity records are created for resolved entities."""
        entities = self.persistence_service.get_or_create_marine_entities(
            session=self.session,
            resolved_entity_names=["Thunnus albacares", "Katsuwonus pelamis"],
            taxon_id_map={"Thunnus albacares": "urn:lsid:marinespecies.org:taxname:127027"},
            source_name="NBFGR Survey",
        )
        self.session.commit()

        self.assertEqual(len(entities), 2)
        self.assertIn("Thunnus albacares", entities)
        self.assertIn("Katsuwonus pelamis", entities)

        thunnus = self.session.execute(
            select(MarineEntity).where(MarineEntity.canonical_name == "Thunnus albacares")
        ).scalar_one()
        self.assertEqual(thunnus.entity_type, "species")
        self.assertEqual(thunnus.taxon_id, "urn:lsid:marinespecies.org:taxname:127027")

    def test_07_marine_entity_reused_rather_than_duplicated(self):
        """7. Verify MarineEntity records are reused instead of duplicated across calls/datasets."""
        # Initial creation
        entities1 = self.persistence_service.get_or_create_marine_entities(
            session=self.session,
            resolved_entity_names=["Gadus morhua"],
            source_name="Survey 1",
        )
        self.session.commit()
        id1 = entities1["Gadus morhua"].id

        # Second call with same entity
        entities2 = self.persistence_service.get_or_create_marine_entities(
            session=self.session,
            resolved_entity_names=["Gadus morhua", "Salmo salar"],
            source_name="Survey 2",
        )
        self.session.commit()
        id2 = entities2["Gadus morhua"].id

        # Must have same ID (reused)
        self.assertEqual(id1, id2)

        # Total rows in table must be 2 (Gadus morhua and Salmo salar)
        total_entities = self.session.execute(select(MarineEntity)).scalars().all()
        self.assertEqual(len(total_entities), 2)

    def test_08_resolved_biodiversity_observations_receive_entity_id(self):
        """8. Verify resolved biodiversity observations are linked to MarineEntity.id."""
        dataset = Dataset(
            dataset_name="Resolved Test",
            file_name="res.csv",
            file_type="csv",
            row_count=1,
            column_count=2,
            processing_status="PROCESSING",
        )
        self.session.add(dataset)
        self.session.flush()

        entity = MarineEntity(canonical_name="Ostichthys acanthorhinus", entity_type="species")
        self.session.add(entity)
        self.session.flush()

        bio_df = pd.DataFrame({
            "species_name": ["Ostichthys acanthorhinus"],
            "occurrence_id": ["OCC-101"],
        })

        self.persistence_service.persist_biodiversity_observations(
            session=self.session,
            dataset_id=dataset.id,
            df=bio_df,
            species_to_entity_id={"Ostichthys acanthorhinus": entity.id},
        )
        self.session.commit()

        obs = self.session.execute(
            select(BiodiversityObservation).where(BiodiversityObservation.dataset_id == dataset.id)
        ).scalar_one()

        self.assertIsNotNone(obs.entity_id)
        self.assertEqual(obs.entity_id, entity.id)

    def test_09_unresolved_observations_keep_entity_id_null(self):
        """9. Verify unresolved or review observations strictly retain entity_id = NULL."""
        dataset = Dataset(
            dataset_name="Unresolved Test",
            file_name="unres.csv",
            file_type="csv",
            row_count=2,
            column_count=2,
            processing_status="PROCESSING",
        )
        self.session.add(dataset)
        self.session.flush()

        bio_df = pd.DataFrame({
            "species_name": ["Pterygotrigla hemisticta", "Unknown taxon sp."],
            "occurrence_id": ["OCC-201", "OCC-202"],
        })

        # No mapping provided for these species
        self.persistence_service.persist_biodiversity_observations(
            session=self.session,
            dataset_id=dataset.id,
            df=bio_df,
            species_to_entity_id={},
        )
        self.session.commit()

        obs_list = self.session.execute(
            select(BiodiversityObservation).where(BiodiversityObservation.dataset_id == dataset.id)
        ).scalars().all()

        self.assertEqual(len(obs_list), 2)
        for obs in obs_list:
            self.assertIsNone(obs.entity_id)

    def test_10_entity_match_evidence_persisted(self):
        """10. Verify EntityMatch stores complete AI evidence without modification."""
        candidate_matches = [
            {
                "entity_1": "Ostichthys acanthorhinus",
                "entity_2": "Ostichthys acanthurhinus",
                "bert_score": 0.9450,
                "fuzzy_score": 0.9060,
                "combined_score": 0.9333,
                "taxonomy_status": "MATCH",
                "decision": DECISION_MATCH,
                "confidence_score": 0.9525,  # Empirical evidence score
            },
            {
                "entity_1": "Pterygotrigla hemisticta",
                "entity_2": "Pterygotrigla hemistica",
                "bert_score": 0.9510,
                "fuzzy_score": 0.9700,
                "combined_score": 0.9567,
                "taxonomy_status": "MISMATCH",
                "decision": DECISION_NEEDS_VERIFICATION,
                "confidence_score": 0.5000,
            }
        ]

        count = self.persistence_service.persist_entity_matches(
            session=self.session,
            candidate_matches=candidate_matches,
        )
        self.session.commit()

        self.assertEqual(count, 2)
        matches = self.session.execute(select(EntityMatch)).scalars().all()
        self.assertEqual(len(matches), 2)

        m1 = matches[0]
        self.assertEqual(m1.entity_1_name, "Ostichthys acanthorhinus")
        self.assertEqual(m1.entity_2_name, "Ostichthys acanthurhinus")
        self.assertAlmostEqual(m1.bert_score, 0.9450, places=3)
        self.assertAlmostEqual(m1.fuzzy_score, 0.9060, places=3)
        self.assertAlmostEqual(m1.combined_score, 0.9333, places=3)
        self.assertEqual(m1.taxonomy_status, "MATCH")
        self.assertEqual(m1.decision, DECISION_MATCH)
        self.assertAlmostEqual(m1.confidence_score, 0.9525, places=3)

        m2 = matches[1]
        self.assertEqual(m2.decision, DECISION_NEEDS_VERIFICATION)
        self.assertEqual(m2.taxonomy_status, "MISMATCH")

    def test_11_processing_failure_causes_transaction_rollback(self):
        """11. Verify failure during processing or persistence causes session rollback."""
        orchestrator = DataIngestionService(
            persistence_service=self.persistence_service,
        )

        # Mock the processing pipeline to raise an exception
        mock_pipeline = MagicMock()
        mock_pipeline.process.side_effect = RuntimeError("Simulated AI pipeline failure")
        orchestrator.processing_pipeline = mock_pipeline

        sample_csv = "Sta_ID,T_degC\n001.0,15.2\n"

        with self.assertRaises(RuntimeError):
            orchestrator.process_and_persist(
                session=self.session,
                file_input=io.BytesIO(sample_csv.encode("utf-8")),
                filename="failing_dataset.csv",
            )

        # Assert database was rolled back and no orphan datasets exist
        datasets = self.session.execute(select(Dataset)).scalars().all()
        self.assertEqual(len(datasets), 0)

        observations = self.session.execute(select(OceanObservation)).scalars().all()
        self.assertEqual(len(observations), 0)

    def test_12_end_to_end_synthetic_ocean_dataset(self):
        """12. End-to-end integration test with synthetic oceanographic dataset."""
        ocean_csv = (
            "Sta_ID,Date,Lat_Deg,Depthm,T_degC,Salnty,O2ml_L,NO3uM\n"
            "080.0 050.0,2023-05-10,32.5,10.0,-1.5,33.2,5.8,-0.02\n"
            "080.0 055.0,2023-05-10,32.7,20.0,14.2,33.9,5.1,1.20\n"
            "080.0 060.0,2023-05-10,32.9,50.0,12.0,34.1,4.9,2.50\n"
        )

        orchestrator = DataIngestionService(
            persistence_service=self.persistence_service,
        )

        dataset, result, summary = orchestrator.process_and_persist(
            session=self.session,
            file_input=io.BytesIO(ocean_csv.encode("utf-8")),
            filename="synthetic_calcofi.csv",
            dataset_name="Synthetic Oceanographic Survey",
            source="CalCOFI Hydrographic Program",
        )

        self.assertEqual(dataset.processing_status, "COMPLETED")
        self.assertEqual(dataset.data_type, "oceanographic")
        self.assertEqual(summary["ocean_observations_count"], 3)
        self.assertEqual(summary["biodiversity_observations_count"], 0)

        # Verify rows in DB
        rows = self.session.execute(
            select(OceanObservation).where(OceanObservation.dataset_id == dataset.id)
        ).scalars().all()
        self.assertEqual(len(rows), 3)

        # Verify negative values preserved
        self.assertAlmostEqual(rows[0].temperature_c, -1.5, places=2)
        self.assertAlmostEqual(rows[0].nitrate_um, -0.02, places=2)

        # Verify station_id and depth
        self.assertEqual(rows[0].station_id, "080.0 050.0")
        self.assertEqual(rows[0].depth_m, 10.0)

    def test_13_end_to_end_synthetic_biodiversity_dataset_mock_taxonomy(self):
        """13. End-to-end integration test with synthetic biodiversity dataset and mock taxonomy."""
        # 4 records containing:
        # - Benchmark pair matching: Ostichthys acanthorhinus & Ostichthys acanthurhinus (same taxon ID)
        # - Benchmark pair needs review: Pterygotrigla hemisticta & Pterygotrigla hemistica (different taxon ID)
        bio_df = pd.DataFrame({
            "scientificName": [
                "Ostichthys acanthorhinus",
                "Ostichthys acanthurhinus",
                "Pterygotrigla hemisticta",
                "Pterygotrigla hemistica",
            ],
            "scientificNameID": [
                "urn:lsid:marinespecies.org:taxname:217936",
                "urn:lsid:marinespecies.org:taxname:217936",
                "urn:lsid:marinespecies.org:taxname:123456",
                "urn:lsid:marinespecies.org:taxname:654321",
            ],
            "decimalLatitude": [11.2, 11.2, 15.4, 15.4],
            "decimalLongitude": [72.5, 72.5, 82.1, 82.1],
            "locality": ["Arabian Sea", "Arabian Sea", "Bay of Bengal", "Bay of Bengal"],
        })

        mock_verifier = MagicMock()
        mock_verifier.verify_species_name.return_value = {
            "verification_status": "UNAVAILABLE"
        }

        pipeline = DataProcessingPipeline(
            taxonomy_verifier=mock_verifier,
            candidate_similarity_cutoff=0.60,
        )

        orchestrator = DataIngestionService(
            processing_pipeline=pipeline,
            persistence_service=self.persistence_service,
        )

        dataset, result, summary = orchestrator.process_and_persist(
            session=self.session,
            file_input=bio_df,
            filename="synthetic_nbfgr.csv",
            dataset_name="NBFGR Marine Specimen Collection",
            source="NBFGR",
        )

        self.assertEqual(dataset.processing_status, "COMPLETED")
        self.assertEqual(dataset.data_type, "biodiversity")
        self.assertEqual(summary["biodiversity_observations_count"], 4)
        self.assertGreaterEqual(summary["matches_persisted_count"], 2)

        # Check MarineEntity created for the resolved canonical species
        canonical_entities = self.session.execute(select(MarineEntity)).scalars().all()
        canonical_names = [e.canonical_name for e in canonical_entities]
        self.assertIn("Ostichthys acanthorhinus", canonical_names)

        # Check observation linking
        observations = self.session.execute(
            select(BiodiversityObservation).where(BiodiversityObservation.dataset_id == dataset.id)
        ).scalars().all()
        self.assertEqual(len(observations), 4)

        for obs in observations:
            if "Ostichthys" in obs.species_name:
                # Resolved pair should have an entity_id linked
                self.assertIsNotNone(obs.entity_id)
            elif "Pterygotrigla" in obs.species_name:
                # Review / unverified pair must retain entity_id = NULL
                self.assertIsNone(obs.entity_id)

        # Check EntityMatch table has evidence preserved
        matches = self.session.execute(select(EntityMatch)).scalars().all()
        self.assertGreaterEqual(len(matches), 2)
        decisions = [m.decision for m in matches]
        self.assertIn(DECISION_MATCH, decisions)
        self.assertIn(DECISION_NEEDS_VERIFICATION, decisions)


if __name__ == "__main__":
    unittest.main()
