"""Unit and API integration tests for Phase 2 Human-in-the-Loop Taxonomic Verification.

Tests:
1. Candidate pair evidence endpoint (GET /matches/{id}/evidence) returns accurate dual-entity data.
2. Correct AphiaID and source dataset provenance metadata for both entities.
3. Correct taxonomy explanation and score weighting breakdown.
4. All four researcher verification actions:
   - CONFIRM SAME SPECIES: Marks confirmed match, links observations, prevents duplicate canonical entities.
   - LIKELY SAME: Retains pair as candidate, does not merge canonical entities or link observations.
   - DIFFERENT SPECIES: Retains entities and observations as separate.
   - NEEDS FURTHER VERIFICATION: Retains candidate unresolved for subsequent peer review.
5. Persistence of reviewer comments, timestamp, and reviewer ID.
6. Verification history audit trail (GET /matches/{id}/history) is append-only and immutable.
7. Verification stats endpoint (GET /matches/stats/verification) returns accurate workflow metrics.
8. Non-overwriting guarantee: automated decision, bert_score, fuzzy_score, combined_score are preserved.
9. Security: Unauthenticated or unauthorized users are blocked from submitting decisions.
"""

import os
import sys
import unittest
from datetime import datetime, timezone
from sqlalchemy import create_engine, select, func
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
from app.models.user import User
from app.models.dataset import Dataset
from app.models.marine_entity import MarineEntity
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.entity_match import EntityMatch
from app.models.taxonomy_reference import TaxonomyReference
from app.models.verification_history import VerificationHistory
from app.core.auth import hash_password, create_access_token


class TestTaxonomicVerification(unittest.TestCase):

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

        # Seed test researcher user
        session = self.TestingSessionLocal()
        try:
            user = User(
                id=1,
                email="researcher@oceanbio.ai",
                hashed_password=hash_password("SecurePassword123!"),
                full_name="Dr. Marine Biologist",
                role="researcher",
                is_active=True,
            )
            session.add(user)

            # Seed dataset
            dataset = Dataset(
                id=10,
                dataset_name="NBFGR Indian Marine Specimen Collection",
                source="NBFGR",
                data_type="biodiversity",
                file_name="nbfgr_collection.csv",
                file_type="csv",
                row_count=100,
                column_count=15,
                processing_status="COMPLETED",
            )
            session.add(dataset)

            # Seed taxonomy references
            t1 = TaxonomyReference(aphia_id=401103, scientific_name="Pterygotrigla hemistica")
            t2 = TaxonomyReference(aphia_id=277041, scientific_name="Pterygotrigla hemisticta")
            session.add_all([t1, t2])

            # Seed canonical entities
            e1 = MarineEntity(id=50, canonical_name="Pterygotrigla hemistica", taxon_id="401103")
            e2 = MarineEntity(id=51, canonical_name="Pterygotrigla hemisticta", taxon_id="277041")
            session.add_all([e1, e2])

            # Seed observations
            obs1 = BiodiversityObservation(
                id=101,
                dataset_id=10,
                entity_id=50,
                record_id="NBFGR-001",
                species_name="Pterygotrigla hemistica",
                taxon_id="urn:lsid:marinespecies.org:taxname:401103",
                locality="Sakthikulangara",
                latitude=8.457,
                longitude=75.320,
                event_date="2025-04-04",
                basis_of_record="PreservedSpecimen",
            )
            obs2 = BiodiversityObservation(
                id=102,
                dataset_id=10,
                entity_id=51,
                record_id="NBFGR-002",
                species_name="Pterygotrigla hemisticta",
                taxon_id="urn:lsid:marinespecies.org:taxname:277041",
                locality="Munambam",
                latitude=9.351,
                longitude=75.311,
                event_date="2024-09-07",
                basis_of_record="HumanObservation",
            )
            session.add_all([obs1, obs2])

            # Seed candidate match pair
            match = EntityMatch(
                id=1,
                entity_1_name="Pterygotrigla hemistica",
                entity_2_name="Pterygotrigla hemisticta",
                entity_1_id=50,
                entity_2_id=51,
                bert_score=0.9805,
                fuzzy_score=0.9787,
                combined_score=0.9799,
                taxonomy_status="CONFLICTING",
                decision="NEEDS_TAXONOMY_VERIFICATION",
                confidence_score=0.5000,
            )
            session.add(match)
            session.commit()
        finally:
            session.close()

        self.auth_token = create_access_token(user_id=1, email="researcher@oceanbio.ai", role="researcher")
        self.auth_headers = {"Authorization": f"Bearer {self.auth_token}"}

    def tearDown(self):
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=self.engine)

    def test_01_candidate_pair_evidence_display(self):
        """1. GET /matches/{id}/evidence returns complete dual-entity evidence panel payload."""
        response = self.client.get("/matches/1/evidence")
        self.assertEqual(response.status_code, 200)
        data = response.json()

        # Check basic match identifiers
        self.assertEqual(data["match_id"], 1)
        self.assertEqual(data["entity_1_name"], "Pterygotrigla hemistica")
        self.assertEqual(data["entity_2_name"], "Pterygotrigla hemisticta")

        # Species Identity checks
        e1_id = data["entity_1_identity"]
        self.assertEqual(e1_id["original_name"], "Pterygotrigla hemistica")
        self.assertEqual(e1_id["aphia_id"], 401103)
        self.assertEqual(e1_id["taxonomic_rank"], "Species")
        self.assertEqual(e1_id["accepted_name"], "Pterygotrigla hemistica")
        self.assertEqual(e1_id["authority"], "World Register of Marine Species (WoRMS)")

        e2_id = data["entity_2_identity"]
        self.assertEqual(e2_id["original_name"], "Pterygotrigla hemisticta")
        self.assertEqual(e2_id["aphia_id"], 277041)

        # Source information checks
        e1_src = data["entity_1_source"]
        self.assertEqual(e1_src["dataset_name"], "NBFGR Indian Marine Specimen Collection")
        self.assertEqual(e1_src["dataset_id"], 10)
        self.assertEqual(e1_src["record_id"], "NBFGR-001")
        self.assertEqual(e1_src["locality"], "Sakthikulangara")
        self.assertAlmostEqual(e1_src["latitude"], 8.457, places=3)
        self.assertAlmostEqual(e1_src["longitude"], 75.320, places=3)
        self.assertEqual(e1_src["event_date"], "2025-04-04")

        # Matching evidence checks
        m_ev = data["matching_evidence"]
        self.assertAlmostEqual(m_ev["bert_score"], 0.9805, places=4)
        self.assertAlmostEqual(m_ev["fuzzy_score"], 0.9787, places=4)
        self.assertAlmostEqual(m_ev["combined_score"], 0.9799, places=4)
        self.assertEqual(m_ev["bert_weight"], 0.70)
        self.assertEqual(m_ev["fuzzy_weight"], 0.30)
        self.assertEqual(m_ev["automated_decision"], "NEEDS_TAXONOMY_VERIFICATION")
        self.assertIn("NOT a calibrated probability", m_ev["score_disclaimer"])

        # Taxonomy verification evidence
        tax_ev = data["taxonomy_evidence"]
        self.assertEqual(tax_ev["aphia_id_1"], 401103)
        self.assertEqual(tax_ev["aphia_id_2"], 277041)
        self.assertFalse(tax_ev["aphia_ids_identical"])
        self.assertTrue(tax_ev["distinct_accepted_taxa"])
        self.assertEqual(tax_ev["taxonomy_status"], "CONFLICTING")
        self.assertIn("401103 vs AphiaID 277041", tax_ev["explanation"])
        self.assertIn("aphia.php?p=taxdetails&id=401103", tax_ev["reference_link_1"])

    def test_02_confirm_same_species_action_and_observation_linking(self):
        """2. CONFIRM_SAME_SPECIES marks pair as confirmed match, links observations, prevents duplicate entities."""
        payload = {
            "decision": "CONFIRM_SAME_SPECIES",
            "notes": "Verified against recent revision by ichthyologist Dr. Smith. Hemistica is an accepted spelling variant / synonym.",
        }
        response = self.client.post("/matches/1/verify", json=payload, headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)
        res_data = response.json()
        self.assertTrue(res_data["success"])
        self.assertEqual(res_data["researcher_decision"], "CONFIRMED_MATCH")
        self.assertEqual(res_data["verified_by"], "Dr. Marine Biologist")
        self.assertGreaterEqual(res_data["observations_linked"], 1)

        # Check DB state
        session = self.TestingSessionLocal()
        try:
            m = session.execute(select(EntityMatch).where(EntityMatch.id == 1)).scalar_one()
            self.assertEqual(m.researcher_decision, "CONFIRMED_MATCH")
            self.assertEqual(m.verified_by_user_id, 1)
            self.assertIsNotNone(m.verified_at)
            self.assertIn("Dr. Smith", m.researcher_notes)

            # Automated evidence was preserved and NOT overwritten
            self.assertEqual(m.decision, "NEEDS_TAXONOMY_VERIFICATION")
            self.assertAlmostEqual(m.bert_score, 0.9805, places=4)
            self.assertAlmostEqual(m.combined_score, 0.9799, places=4)

            # Observations linked to canonical entity (id=50)
            obs1 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 101)).scalar_one()
            obs2 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 102)).scalar_one()
            self.assertEqual(obs1.entity_id, 50)
            self.assertEqual(obs2.entity_id, 50)

            # Original observations and specimen records were preserved
            self.assertEqual(obs1.species_name, "Pterygotrigla hemistica")
            self.assertEqual(obs2.species_name, "Pterygotrigla hemisticta")
            self.assertEqual(obs2.record_id, "NBFGR-002")

            # Audit history entry created
            history = session.execute(
                select(VerificationHistory).where(VerificationHistory.match_id == 1)
            ).scalars().all()
            self.assertEqual(len(history), 1)
            self.assertEqual(history[0].decision, "CONFIRMED_MATCH")
            self.assertEqual(history[0].reviewer_name, "Dr. Marine Biologist")
        finally:
            session.close()

    def test_03_likely_same_action_does_not_merge(self):
        """3. LIKELY_SAME records candidate status without merging observations or entities."""
        payload = {
            "decision": "LIKELY_SAME",
            "notes": "Morphological characters match; awaiting molecular confirmation from tissue samples.",
        }
        response = self.client.post("/matches/1/verify", json=payload, headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)

        session = self.TestingSessionLocal()
        try:
            m = session.execute(select(EntityMatch).where(EntityMatch.id == 1)).scalar_one()
            self.assertEqual(m.researcher_decision, "LIKELY_SAME")

            # Observations remain distinct and unmerged
            obs1 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 101)).scalar_one()
            obs2 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 102)).scalar_one()
            self.assertEqual(obs1.entity_id, 50)
            self.assertEqual(obs2.entity_id, 51)
        finally:
            session.close()

    def test_04_different_species_action_keeps_separate(self):
        """4. DIFFERENT_SPECIES keeps entities strictly separate with rationale."""
        payload = {
            "decision": "DIFFERENT_SPECIES",
            "notes": "Different gill raker count and pectoral fin coloration confirm distinct biological species.",
        }
        response = self.client.post("/matches/1/verify", json=payload, headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)

        session = self.TestingSessionLocal()
        try:
            m = session.execute(select(EntityMatch).where(EntityMatch.id == 1)).scalar_one()
            self.assertEqual(m.researcher_decision, "DIFFERENT_SPECIES")

            # Observations remain separate
            obs1 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 101)).scalar_one()
            obs2 = session.execute(select(BiodiversityObservation).where(BiodiversityObservation.id == 102)).scalar_one()
            self.assertEqual(obs1.entity_id, 50)
            self.assertEqual(obs2.entity_id, 51)
        finally:
            session.close()

    def test_05_needs_further_verification_action(self):
        """5. NEEDS_FURTHER_VERIFICATION retains candidate unresolved for peer review."""
        payload = {
            "decision": "NEEDS_FURTHER_VERIFICATION",
            "notes": "Need to consult WoRMS taxonomic editor for triglids.",
        }
        response = self.client.post("/matches/1/verify", json=payload, headers=self.auth_headers)
        self.assertEqual(response.status_code, 200)

        session = self.TestingSessionLocal()
        try:
            m = session.execute(select(EntityMatch).where(EntityMatch.id == 1)).scalar_one()
            self.assertEqual(m.researcher_decision, "NEEDS_FURTHER_VERIFICATION")
        finally:
            session.close()

    def test_06_verification_history_and_audit_trail(self):
        """6. Multiple verification actions are appended to history rather than overwriting."""
        self.client.post("/matches/1/verify", json={"decision": "LIKELY_SAME", "notes": "First review"}, headers=self.auth_headers)
        self.client.post("/matches/1/verify", json={"decision": "CONFIRM_SAME_SPECIES", "notes": "Second review after evidence"}, headers=self.auth_headers)

        res = self.client.get("/matches/1/history")
        self.assertEqual(res.status_code, 200)
        history = res.json()
        self.assertEqual(len(history), 2)
        # Most recent first
        self.assertEqual(history[0]["decision"], "CONFIRMED_MATCH")
        self.assertEqual(history[0]["comments"], "Second review after evidence")
        self.assertEqual(history[1]["decision"], "LIKELY_SAME")
        self.assertEqual(history[1]["comments"], "First review")

    def test_07_verification_stats_and_filtering(self):
        """7. GET /matches/stats/verification returns correct metrics; GET /matches filters by verification_status and aphia_id."""
        # Initial stats: 1 pending verification
        res_stats = self.client.get("/matches/stats/verification")
        self.assertEqual(res_stats.status_code, 200)
        stats = res_stats.json()
        self.assertEqual(stats["pending_verification"], 1)
        self.assertEqual(stats["researcher_confirmed_matches"], 0)

        # Filter by pending
        res_filter_pending = self.client.get("/matches?verification_status=PENDING")
        self.assertEqual(res_filter_pending.status_code, 200)
        self.assertEqual(res_filter_pending.json()["total"], 1)

        # Filter by aphia_id
        res_filter_aphia = self.client.get("/matches?aphia_id=401103")
        self.assertEqual(res_filter_aphia.status_code, 200)
        self.assertEqual(res_filter_aphia.json()["total"], 1)

        # Submit confirmed match
        self.client.post("/matches/1/verify", json={"decision": "CONFIRM_SAME_SPECIES", "notes": "Approved"}, headers=self.auth_headers)

        # Re-check stats
        res_stats_after = self.client.get("/matches/stats/verification")
        stats_after = res_stats_after.json()
        self.assertEqual(stats_after["pending_verification"], 0)
        self.assertEqual(stats_after["researcher_confirmed_matches"], 1)

    def test_08_security_unauthenticated_or_unauthorized_blocked(self):
        """8. Verification actions require authenticated researcher; unauthorized calls receive 401/403."""
        # Unauthenticated request -> 401
        res_unauth = self.client.post("/matches/1/verify", json={"decision": "CONFIRM_SAME_SPECIES"})
        self.assertEqual(res_unauth.status_code, 401)

        # Non-researcher role user -> 403
        guest_token = create_access_token(user_id=99, email="guest@oceanbio.ai", role="guest")
        session = self.TestingSessionLocal()
        try:
            guest_user = User(
                id=99,
                email="guest@oceanbio.ai",
                hashed_password=hash_password("GuestPass123!"),
                role="guest",
                is_active=True,
            )
            session.add(guest_user)
            session.commit()
        finally:
            session.close()

        res_forbidden = self.client.post(
            "/matches/1/verify",
            json={"decision": "CONFIRM_SAME_SPECIES"},
            headers={"Authorization": f"Bearer {guest_token}"},
        )
        self.assertEqual(res_forbidden.status_code, 403)


if __name__ == "__main__":
    unittest.main()

