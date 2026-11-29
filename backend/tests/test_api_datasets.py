"""API tests for FastAPI endpoints: /health and /datasets/upload.

Tests:
1. GET /health returns 200 and {"status": "ok"}.
2. POST /datasets/upload with valid CSV ingests, processes, and persists data (returns 200).
3. POST /datasets/upload with valid XLSX ingests, processes, and persists data (returns 200).
4. POST /datasets/upload with unsupported file extension (.pdf, .txt) returns 4xx error.
5. POST /datasets/upload with empty file returns 4xx error.
6. Processing failure triggers transaction rollback without leaving partial/orphan records.
7. POST /datasets/upload with biodiversity dataset links canonical entities and persists observations.
"""

import os
import sys
import io
import shutil
import tempfile
import unittest
from unittest.mock import MagicMock
import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from fastapi.testclient import TestClient

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.models import Dataset, OceanObservation, BiodiversityObservation, MarineEntity
from app.api.routes import datasets as datasets_route
from app.services.data_ingestion_service import DataIngestionService
from app.services.processing_pipeline import DataProcessingPipeline


class TestApiDatasets(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        # Configure SQLite in-memory engine with StaticPool for thread-safe tests
        from sqlalchemy.pool import StaticPool
        cls.engine = create_engine(
            "sqlite:///:memory:",
            echo=False,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool,
        )
        cls.TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=cls.engine)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        cls.engine.dispose()

    def setUp(self):
        # Create all tables on SQLite in-memory
        Base.metadata.create_all(bind=self.engine)

        # Isolated upload directory for testing
        self.test_upload_dir = tempfile.mkdtemp(prefix="oceanbio_test_uploads_")
        datasets_route.UPLOAD_DIR = self.test_upload_dir

        # Dependency override for DB session
        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    def tearDown(self):
        # Clean up dependency overrides
        app.dependency_overrides.clear()
        datasets_route.UPLOAD_DIR = None

        # Clean up temporary upload directory
        if os.path.exists(self.test_upload_dir):
            shutil.rmtree(self.test_upload_dir, ignore_errors=True)

        # Drop tables
        Base.metadata.drop_all(bind=self.engine)

    def test_01_health_endpoint(self):
        """1. GET /health must return 200 and {'status': 'ok'}."""
        response = self.client.get("/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})

    def test_02_csv_upload_works(self):
        """2. POST /datasets/upload with oceanographic CSV ingests and persists data."""
        csv_data = (
            "Sta_ID,Date,Lat_Deg,Depthm,T_degC,Salnty,NO3uM\n"
            "080.0 050.0,2023-01-01,32.5,10.0,15.2,33.5,-0.02\n"
            "080.0 055.0,2023-01-01,32.7,20.0,14.8,33.7,1.25\n"
        )
        file_bytes = io.BytesIO(csv_data.encode("utf-8"))

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("california_ocean.csv", file_bytes, "text/csv")},
            data={"dataset_name": "CalCOFI Test Run", "source": "CalCOFI"},
        )

        self.assertEqual(response.status_code, 200)
        json_data = response.json()

        # Validate response schema fields
        self.assertIn("id", json_data)
        self.assertIn("dataset_id", json_data)
        self.assertEqual(json_data["dataset_name"], "CalCOFI Test Run")
        self.assertEqual(json_data["original_filename"], "california_ocean.csv")
        self.assertEqual(json_data["file_type"], "csv")
        self.assertEqual(json_data["row_count"], 2)
        self.assertEqual(json_data["column_count"], 7)
        self.assertEqual(json_data["processing_status"], "COMPLETED")

        # Verify database contents
        session = self.TestingSessionLocal()
        try:
            dataset = session.execute(select(Dataset)).scalar_one()
            self.assertEqual(dataset.dataset_name, "CalCOFI Test Run")
            self.assertEqual(dataset.processing_status, "COMPLETED")

            observations = session.execute(
                select(OceanObservation).where(OceanObservation.dataset_id == dataset.id)
            ).scalars().all()
            self.assertEqual(len(observations), 2)
            # Confirm negative nutrient offset preserved
            self.assertAlmostEqual(observations[0].nitrate_um, -0.02, places=2)
            self.assertEqual(observations[0].station_id, "080.0 050.0")
        finally:
            session.close()

    def test_03_xlsx_upload_works(self):
        """3. POST /datasets/upload with valid Excel XLSX file works correctly."""
        df = pd.DataFrame({
            "Sta_ID": ["001.0", "002.0", "003.0"],
            "Lat_Deg": [31.5, 31.6, 31.7],
            "Depthm": [5.0, 15.0, 25.0],
            "T_degC": [16.5, 15.1, 13.9],
        })

        buf = io.BytesIO()
        df.to_excel(buf, index=False, engine="openpyxl")
        buf.seek(0)

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("hydro_survey.xlsx", buf, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            data={"source": "Hydrographic Station"},
        )

        self.assertEqual(response.status_code, 200)
        json_data = response.json()

        self.assertEqual(json_data["file_type"], "xlsx")
        self.assertEqual(json_data["row_count"], 3)
        self.assertEqual(json_data["processing_status"], "COMPLETED")

        # Verify DB
        session = self.TestingSessionLocal()
        try:
            obs_count = len(session.execute(select(OceanObservation)).scalars().all())
            self.assertEqual(obs_count, 3)
        finally:
            session.close()

    def test_04_unsupported_file_type_returns_4xx(self):
        """4. Unsupported file formats (.pdf, .txt, .json) must return 400 Bad Request."""
        pdf_bytes = io.BytesIO(b"%PDF-1.4 fake pdf binary stream")

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("survey_report.pdf", pdf_bytes, "application/pdf")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("Unsupported file format", response.json()["detail"])

    def test_05_empty_file_returns_4xx(self):
        """5. Uploading an empty file (0 bytes) must return 400 Bad Request."""
        empty_bytes = io.BytesIO(b"")

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("empty.csv", empty_bytes, "text/csv")},
        )

        self.assertEqual(response.status_code, 400)
        self.assertIn("empty", response.json()["detail"].lower())

    def test_06_processing_failure_does_not_leave_partial_records(self):
        """6. Processing failure causes transaction rollback without leaving partial/orphan records."""
        # Create an orchestrator with a mock pipeline that raises an error midway
        mock_pipeline = MagicMock()
        mock_pipeline.process.side_effect = RuntimeError("Simulated pipeline transformation error")

        failing_ingestion_service = DataIngestionService(
            processing_pipeline=mock_pipeline,
        )

        # Override dependency
        app.dependency_overrides[datasets_route.get_data_ingestion_service] = (
            lambda: failing_ingestion_service
        )

        csv_data = "Sta_ID,T_degC\n080.0,15.2\n"
        file_bytes = io.BytesIO(csv_data.encode("utf-8"))

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("failing_run.csv", file_bytes, "text/csv")},
        )

        # Must return 500 server error
        self.assertEqual(response.status_code, 500)
        self.assertIn("failed", response.json()["detail"].lower())

        # Crucially: verify transaction rollback left ZERO records in the database
        session = self.TestingSessionLocal()
        try:
            datasets = session.execute(select(Dataset)).scalars().all()
            self.assertEqual(len(datasets), 0, "No Dataset record should remain after rollback")

            observations = session.execute(select(OceanObservation)).scalars().all()
            self.assertEqual(len(observations), 0, "No observations should remain after rollback")
        finally:
            session.close()

    def test_07_biodiversity_csv_upload_works(self):
        """7. Biodiversity CSV upload triggers AI pipeline and persists entities & observations."""
        bio_csv = (
            "scientificName,scientificNameID,decimalLatitude,decimalLongitude,locality\n"
            "Ostichthys acanthorhinus,urn:lsid:marinespecies.org:taxname:217936,11.2,72.5,Arabian Sea\n"
            "Ostichthys acanthurhinus,urn:lsid:marinespecies.org:taxname:217936,11.2,72.5,Arabian Sea\n"
        )
        file_bytes = io.BytesIO(bio_csv.encode("utf-8"))

        # Use mock verifier to avoid live external WoRMS API call during test
        mock_verifier = MagicMock()
        mock_verifier.verify_species_name.return_value = {"verification_status": "UNAVAILABLE"}

        pipeline = DataProcessingPipeline(
            taxonomy_verifier=mock_verifier,
            candidate_similarity_cutoff=0.60,
        )
        bio_ingestion_service = DataIngestionService(processing_pipeline=pipeline)

        app.dependency_overrides[datasets_route.get_data_ingestion_service] = (
            lambda: bio_ingestion_service
        )

        response = self.client.post(
            "/datasets/upload",
            files={"file": ("nbfgr_collection.csv", file_bytes, "text/csv")},
            data={"dataset_name": "NBFGR Specimen Survey", "source": "NBFGR"},
        )

        self.assertEqual(response.status_code, 200)
        json_data = response.json()
        self.assertEqual(json_data["processing_status"], "COMPLETED")
        self.assertEqual(json_data["row_count"], 2)

        session = self.TestingSessionLocal()
        try:
            dataset = session.execute(select(Dataset)).scalar_one()
            self.assertEqual(dataset.data_type, "biodiversity")

            # Verify canonical MarineEntity was created
            entities = session.execute(select(MarineEntity)).scalars().all()
            self.assertEqual(len(entities), 1)
            self.assertEqual(entities[0].canonical_name, "Ostichthys acanthorhinus")

            # Verify observations are linked
            bio_obs = session.execute(select(BiodiversityObservation)).scalars().all()
            self.assertEqual(len(bio_obs), 2)
            for obs in bio_obs:
                self.assertEqual(obs.entity_id, entities[0].id)
        finally:
            session.close()

    def test_08_get_datasets_empty_db(self):
        """8. GET /datasets returns empty items list when no datasets are uploaded."""
        response = self.client.get("/datasets")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["total"], 0)
        self.assertEqual(data["page"], 1)
        self.assertEqual(data["total_pages"], 1)

    def test_09_get_datasets_with_data(self):
        """9. GET /datasets returns list of uploaded datasets with pagination."""
        session = self.TestingSessionLocal()
        try:
            d1 = Dataset(dataset_name="Survey A", source="Source 1", data_type="oceanographic", processing_status="COMPLETED")
            d2 = Dataset(dataset_name="Survey B", source="Source 2", data_type="biodiversity", processing_status="COMPLETED")
            session.add_all([d1, d2])
            session.commit()
        finally:
            session.close()

        response = self.client.get("/datasets?page=1&page_size=10")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual(len(data["items"]), 2)
        names = [item["dataset_name"] for item in data["items"]]
        self.assertIn("Survey A", names)
        self.assertIn("Survey B", names)

    def test_10_get_dataset_detail_and_404(self):
        """10. GET /datasets/{id} returns detailed metadata; returns 404 for nonexistent dataset."""
        session = self.TestingSessionLocal()
        try:
            d = Dataset(dataset_name="Deep Sea Survey", data_type="oceanographic", processing_status="COMPLETED")
            session.add(d)
            session.commit()
            dataset_id = d.id

            obs = OceanObservation(dataset_id=dataset_id, station_id="STA-01", temperature_c=14.2)
            session.add(obs)
            session.commit()
        finally:
            session.close()

        # Valid dataset ID
        response = self.client.get(f"/datasets/{dataset_id}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["dataset_name"], "Deep Sea Survey")
        self.assertEqual(data["oceanographic_observation_count"], 1)
        self.assertEqual(data["biodiversity_observation_count"], 0)

        # Nonexistent dataset ID returns 404
        res_404 = self.client.get("/datasets/99999")
        self.assertEqual(res_404.status_code, 404)
        self.assertIn("not found", res_404.json()["detail"].lower())

    def test_11_get_dataset_observations_and_pagination(self):
        """11. GET /datasets/{id}/observations returns paginated observation records."""
        session = self.TestingSessionLocal()
        try:
            d = Dataset(dataset_name="CalCOFI Hydro", data_type="oceanographic", processing_status="COMPLETED")
            session.add(d)
            session.commit()
            ds_id = d.id

            for i in range(5):
                session.add(OceanObservation(dataset_id=ds_id, station_id=f"STA-0{i}", depth_m=float(i * 10)))
            session.commit()
        finally:
            session.close()

        # Query first page of size 2
        response = self.client.get(f"/datasets/{ds_id}/observations?page=1&page_size=2")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 5)
        self.assertEqual(len(data["items"]), 2)
        self.assertEqual(data["total_pages"], 3)
        self.assertEqual(data["observation_type"], "oceanographic")

        # Query page 2
        res_p2 = self.client.get(f"/datasets/{ds_id}/observations?page=2&page_size=2")
        self.assertEqual(res_p2.status_code, 200)
        self.assertEqual(len(res_p2.json()["items"]), 2)

    def test_12_dataset_csv_export_and_404(self):
        """12. GET /datasets/{id}/export streams CSV; 404 on nonexistent dataset; 400 on bad format."""
        session = self.TestingSessionLocal()
        try:
            d = Dataset(dataset_name="Export Ocean Survey", data_type="oceanographic", processing_status="COMPLETED")
            session.add(d)
            session.commit()
            ds_id = d.id

            session.add(OceanObservation(
                dataset_id=ds_id,
                station_id="EX-01",
                temperature_c=-1.4,
                salinity=34.1,
                nitrate_um=-0.03,
            ))
            session.commit()
        finally:
            session.close()

        # Valid CSV export
        res_export = self.client.get(f"/datasets/{ds_id}/export?format=csv")
        self.assertEqual(res_export.status_code, 200)
        self.assertIn("text/csv", res_export.headers.get("content-type", ""))
        content = res_export.text
        self.assertIn("station_id", content)
        self.assertIn("EX-01", content)
        self.assertIn("-1.4", content)
        self.assertIn("-0.03", content)

        # Unsupported format returns 400
        res_bad = self.client.get(f"/datasets/{ds_id}/export?format=json")
        self.assertEqual(res_bad.status_code, 400)

        # Nonexistent dataset returns 404
        res_404 = self.client.get("/datasets/99999/export")
        self.assertEqual(res_404.status_code, 404)

    def test_13_pagination_limits_validation(self):
        """13. Page < 1 or page_size > 100 returns 422 Unprocessable Entity."""
        res_page_zero = self.client.get("/datasets?page=0")
        self.assertEqual(res_page_zero.status_code, 422)

        res_size_large = self.client.get("/datasets?page_size=500")
        self.assertEqual(res_size_large.status_code, 422)


if __name__ == "__main__":
    unittest.main()

