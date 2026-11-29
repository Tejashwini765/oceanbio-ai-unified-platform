"""API tests for canonical marine entities endpoints (GET /entities, GET /entities/{id}).

Tests:
1. GET /entities with empty database.
2. GET /entities after persisting entities.
3. Case-insensitive search by canonical species name.
4. Filter by entity_type.
5. GET /entities/{id} with linked observation details.
6. GET /entities/{id} with nonexistent ID returns 404.
7. Pagination boundary validation.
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


class TestApiEntities(unittest.TestCase):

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

    def test_01_get_entities_empty_db(self):
        """1. GET /entities returns empty list when no entities exist."""
        response = self.client.get("/entities")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["total"], 0)

    def test_02_get_entities_with_records(self):
        """2. GET /entities returns canonical entities with pagination."""
        session = self.TestingSessionLocal()
        try:
            e1 = MarineEntity(canonical_name="Gadus morhua", entity_type="species", taxon_id="urn:123")
            e2 = MarineEntity(canonical_name="Thunnus albacares", entity_type="species", taxon_id="urn:456")
            session.add_all([e1, e2])
            session.commit()
        finally:
            session.close()

        response = self.client.get("/entities?page=1&page_size=10")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 2)
        names = [item["canonical_name"] for item in data["items"]]
        self.assertIn("Gadus morhua", names)
        self.assertIn("Thunnus albacares", names)

    def test_03_entity_search_case_insensitive(self):
        """3. GET /entities?search=... performs case-insensitive substring search."""
        session = self.TestingSessionLocal()
        try:
            e1 = MarineEntity(canonical_name="Paratriacanthodes retrospinis", entity_type="species")
            e2 = MarineEntity(canonical_name="Ostichthys acanthorhinus", entity_type="species")
            session.add_all([e1, e2])
            session.commit()
        finally:
            session.close()

        # Lowercase search
        response = self.client.get("/entities?search=paratriacanthodes")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["items"][0]["canonical_name"], "Paratriacanthodes retrospinis")

        # Uppercase substring
        res_upper = self.client.get("/entities?search=RETROSPINIS")
        self.assertEqual(res_upper.status_code, 200)
        self.assertEqual(res_upper.json()["total"], 1)

    def test_04_entity_type_filter(self):
        """4. GET /entities?entity_type=... filters records by entity_type."""
        session = self.TestingSessionLocal()
        try:
            e1 = MarineEntity(canonical_name="Gadus", entity_type="genus")
            e2 = MarineEntity(canonical_name="Gadus morhua", entity_type="species")
            session.add_all([e1, e2])
            session.commit()
        finally:
            session.close()

        res_genus = self.client.get("/entities?entity_type=genus")
        self.assertEqual(res_genus.status_code, 200)
        self.assertEqual(res_genus.json()["total"], 1)
        self.assertEqual(res_genus.json()["items"][0]["canonical_name"], "Gadus")

    def test_05_get_entity_detail_with_linked_observations(self):
        """5. GET /entities/{id} returns entity metadata and linked observations count."""
        session = self.TestingSessionLocal()
        try:
            ds = Dataset(dataset_name="NBFGR Survey", data_type="biodiversity", processing_status="COMPLETED")
            session.add(ds)
            session.commit()

            e = MarineEntity(canonical_name="Ostichthys acanthorhinus", taxon_id="urn:taxon:217936")
            session.add(e)
            session.commit()
            e_id = e.id

            obs1 = BiodiversityObservation(dataset_id=ds.id, entity_id=e_id, species_name="Ostichthys acanthorhinus", locality="Arabian Sea")
            obs2 = BiodiversityObservation(dataset_id=ds.id, entity_id=e_id, species_name="Ostichthys acanthurhinus", locality="Arabian Sea")
            session.add_all([obs1, obs2])
            session.commit()
        finally:
            session.close()

        response = self.client.get(f"/entities/{e_id}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["canonical_name"], "Ostichthys acanthorhinus")
        self.assertEqual(data["taxon_id"], "urn:taxon:217936")
        self.assertEqual(data["linked_observations_count"], 2)
        self.assertEqual(data["observations"]["total"], 2)
        self.assertEqual(len(data["observations"]["items"]), 2)

    def test_06_nonexistent_entity_returns_404(self):
        """6. GET /entities/{id} returns 404 for invalid ID."""
        response = self.client.get("/entities/99999")
        self.assertEqual(response.status_code, 404)
        self.assertIn("not found", response.json()["detail"].lower())

    def test_07_entity_pagination_validation(self):
        """7. Invalid page parameters return 422 Unprocessable Entity."""
        res_neg = self.client.get("/entities?page=-1")
        self.assertEqual(res_neg.status_code, 422)

        res_over = self.client.get("/entities?page_size=200")
        self.assertEqual(res_over.status_code, 422)


if __name__ == "__main__":
    unittest.main()
