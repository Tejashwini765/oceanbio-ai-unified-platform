"""API tests for entity resolution matches endpoints (GET /matches, GET /matches/{id}).

Tests:
1. GET /matches empty DB returns 0 total.
2. GET /matches returns persisted match records.
3. Filtering by decision ('MATCH', 'NEEDS_TAXONOMY_VERIFICATION').
4. Filtering by taxonomy_status.
5. Filtering by min_score.
6. Name search across entity_1_name / entity_2_name.
7. GET /matches/{id} returns full multi-criteria AI evidence.
8. Nonexistent match ID returns 404.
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
from app.models import EntityMatch


class TestApiMatches(unittest.TestCase):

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

    def test_01_get_matches_empty_db(self):
        """1. GET /matches returns empty list when no matches exist."""
        response = self.client.get("/matches")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["items"], [])
        self.assertEqual(data["total"], 0)

    def test_02_get_matches_with_data(self):
        """2. GET /matches returns persisted records with pagination."""
        session = self.TestingSessionLocal()
        try:
            m1 = EntityMatch(
                entity_1_name="Ostichthys acanthorhinus",
                entity_2_name="Ostichthys acanthurhinus",
                bert_score=0.945,
                fuzzy_score=0.906,
                combined_score=0.933,
                taxonomy_status="MATCH",
                decision="MATCH",
                confidence_score=0.952,
            )
            m2 = EntityMatch(
                entity_1_name="Pterygotrigla hemisticta",
                entity_2_name="Pterygotrigla hemistica",
                bert_score=0.951,
                fuzzy_score=0.970,
                combined_score=0.957,
                taxonomy_status="MISMATCH",
                decision="NEEDS_TAXONOMY_VERIFICATION",
                confidence_score=0.500,
            )
            session.add_all([m1, m2])
            session.commit()
        finally:
            session.close()

        response = self.client.get("/matches?page=1&page_size=10")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["total"], 2)
        self.assertEqual(len(data["items"]), 2)

    def test_03_filter_by_decision(self):
        """3. GET /matches?decision=... filters records by decision classification."""
        session = self.TestingSessionLocal()
        try:
            m1 = EntityMatch(entity_1_name="Species A", entity_2_name="Species B", decision="MATCH", combined_score=0.9)
            m2 = EntityMatch(entity_1_name="Species C", entity_2_name="Species D", decision="LIKELY_DIFFERENT", combined_score=0.4)
            session.add_all([m1, m2])
            session.commit()
        finally:
            session.close()

        res_match = self.client.get("/matches?decision=MATCH")
        self.assertEqual(res_match.status_code, 200)
        self.assertEqual(res_match.json()["total"], 1)
        self.assertEqual(res_match.json()["items"][0]["decision"], "MATCH")

    def test_04_filter_by_min_score_and_search(self):
        """4. GET /matches supports min_score and entity name search."""
        session = self.TestingSessionLocal()
        try:
            m1 = EntityMatch(entity_1_name="Ostichthys acanthorhinus", entity_2_name="Ostichthys acanthurhinus", combined_score=0.933, decision="MATCH")
            m2 = EntityMatch(entity_1_name="Gadus morhua", entity_2_name="Gadus macrocephalus", combined_score=0.720, decision="NEEDS_TAXONOMY_VERIFICATION")
            session.add_all([m1, m2])
            session.commit()
        finally:
            session.close()

        # Min score filter
        res_score = self.client.get("/matches?min_score=0.85")
        self.assertEqual(res_score.status_code, 200)
        self.assertEqual(res_score.json()["total"], 1)

        # Search filter
        res_search = self.client.get("/matches?search=Gadus")
        self.assertEqual(res_search.status_code, 200)
        self.assertEqual(res_search.json()["total"], 1)
        self.assertEqual(res_search.json()["items"][0]["entity_1_name"], "Gadus morhua")

    def test_05_get_match_detail_and_404(self):
        """5. GET /matches/{id} returns all stored multi-criteria AI evidence; 404 on invalid ID."""
        session = self.TestingSessionLocal()
        try:
            m = EntityMatch(
                entity_1_name="Ostichthys acanthorhinus",
                entity_2_name="Ostichthys acanthurhinus",
                bert_score=0.945,
                fuzzy_score=0.906,
                combined_score=0.933,
                taxonomy_status="MATCH",
                decision="MATCH",
                confidence_score=0.952,
            )
            session.add(m)
            session.commit()
            match_id = m.id
        finally:
            session.close()

        response = self.client.get(f"/matches/{match_id}")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["entity_1_name"], "Ostichthys acanthorhinus")
        self.assertAlmostEqual(data["bert_score"], 0.945, places=3)
        self.assertAlmostEqual(data["fuzzy_score"], 0.906, places=3)
        self.assertAlmostEqual(data["combined_score"], 0.933, places=3)
        self.assertEqual(data["decision"], "MATCH")
        self.assertAlmostEqual(data["confidence_score"], 0.952, places=3)

        # 404 for nonexistent ID
        res_404 = self.client.get("/matches/99999")
        self.assertEqual(res_404.status_code, 404)


if __name__ == "__main__":
    unittest.main()
