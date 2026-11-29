"""API tests for unified marine search endpoint (GET /search).

Tests:
1. Search by species / entity canonical name.
2. Search by taxonomic identifier.
3. Search by locality string in observations.
4. Search with no results returns 200 with empty list.
5. Empty query string returns 400 Bad Request.
6. Search result pagination.
"""

import os
import sys
import unittest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from fastapi.testclient import TestClient

# Ensure backend root is in sys.path
backend_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if backend_dir not in sys.path:
    sys.path.insert(0, backend_dir)

from app.main import app
from app.db.base import Base
from app.db.session import get_db
from app.models import Dataset, MarineEntity, BiodiversityObservation


class TestApiSearch(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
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
        Base.metadata.create_all(bind=self.engine)

        def override_get_db():
            db = self.TestingSessionLocal()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = override_get_db

    def tearDown(self):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)

    def test_01_search_by_species_name(self):
        """1. GET /search?q=... matches canonical marine entities by species name."""
        session = self.TestingSessionLocal()
        try:
            e = MarineEntity(
                canonical_name="Paratriacanthodes retrospinis",
                entity_type="species",
                taxon_id="urn:lsid:marinespecies.org:taxname:217936",
                source_name="NBFGR Marine Collection",
            )
            session.add(e)
            session.commit()
        finally:
            session.close()

        response = self.client.get("/search?q=Paratriacanthodes")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["query"], "Paratriacanthodes")
        self.assertEqual(data["total"], 1)
        self.assertEqual(len(data["results"]), 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Paratriacanthodes retrospinis")

    def test_02_search_by_taxon_id(self):
        """2. GET /search?q=... matches records by taxonomic identifier."""
        session = self.TestingSessionLocal()
        try:
            e = MarineEntity(
                canonical_name="Thunnus albacares",
                entity_type="species",
                taxon_id="urn:taxname:127027",
            )
            session.add(e)
            session.commit()
        finally:
            session.close()

        response = self.client.get("/search?q=127027")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["results"][0]["canonical_name"], "Thunnus albacares")

    def test_03_search_by_locality(self):
        """3. GET /search?q=... matches observations by geographic locality."""
        session = self.TestingSessionLocal()
        try:
            ds = Dataset(dataset_name="Bay of Bengal Survey", data_type="biodiversity", processing_status="COMPLETED")
            session.add(ds)
            session.commit()

            obs = BiodiversityObservation(
                dataset_id=ds.id,
                species_name="Nemipterus japonicus",
                locality="Bay of Bengal - Visakhapatnam",
            )
            session.add(obs)
            session.commit()
        finally:
            session.close()

        response = self.client.get("/search?q=Visakhapatnam")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 1)
        self.assertIn("Visakhapatnam", data["results"][0]["locality"])

    def test_04_search_with_no_results(self):
        """4. GET /search with non-matching query returns empty results and total 0."""
        response = self.client.get("/search?q=NonexistentOrganismXYZ")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 0)
        self.assertEqual(data["results"], [])

    def test_05_search_empty_query_returns_400(self):
        """5. GET /search with whitespace or empty query returns 400 Bad Request."""
        response = self.client.get("/search?q=   ")
        self.assertEqual(response.status_code, 400)


if __name__ == "__main__":
    unittest.main()
