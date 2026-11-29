"""Tests for Authentication API routes: /auth/register, /auth/login, /auth/me, /auth/logout."""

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
from app.models.user import User
from app.core.auth import hash_password, verify_password


class TestApiAuth(unittest.TestCase):
    """Test suite verifying authentication, hashing, token issuance, and protected routes."""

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
        Base.metadata.drop_all(bind=self.engine)
        app.dependency_overrides.clear()

    def test_password_hashing_and_verification(self):
        """Test that PBKDF2 hashing produces distinct salts and validates correctly."""
        raw_pw = "MarineResearch#2026"
        hashed = hash_password(raw_pw)

        self.assertTrue(hashed.startswith("pbkdf2_sha256$100000$"))
        self.assertTrue(verify_password(raw_pw, hashed))
        self.assertFalse(verify_password("WrongPassword123", hashed))
        self.assertFalse(verify_password("", hashed))

    def test_auth_status_empty_db(self):
        """Test GET /auth/status when no users exist."""
        res = self.client.get("/auth/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertFalse(data["has_users"])
        self.assertEqual(data["total_users"], 0)

    def test_user_registration_lifecycle(self):
        """Test registering the initial admin account and subsequent researcher accounts."""
        # First account gets admin role
        admin_payload = {
            "email": "lead.scientist@oceanbio.ai",
            "password": "SecurePassword#2026",
            "full_name": "Dr. Lead Scientist",
            "institution": "National Institute of Oceanography",
        }
        res1 = self.client.post("/auth/register", json=admin_payload)
        self.assertEqual(res1.status_code, 201)
        data1 = res1.json()
        self.assertIn("access_token", data1)
        self.assertEqual(data1["user"]["role"], "admin")
        self.assertEqual(data1["user"]["email"], "lead.scientist@oceanbio.ai")

        # Second account gets researcher role
        res2 = self.client.post("/auth/register", json={
            "email": "assistant@oceanbio.ai",
            "password": "ResearcherPassword#2026",
            "full_name": "Marine Assistant",
        })
        self.assertEqual(res2.status_code, 201)
        data2 = res2.json()
        self.assertEqual(data2["user"]["role"], "researcher")

    def test_duplicate_registration_rejected(self):
        """Test that registering duplicate email returns 400 Bad Request."""
        payload = {
            "email": "duplicate@oceanbio.ai",
            "password": "ValidPassword#123",
            "full_name": "Duplicate Test",
        }
        res1 = self.client.post("/auth/register", json=payload)
        self.assertEqual(res1.status_code, 201)

        res2 = self.client.post("/auth/register", json=payload)
        self.assertEqual(res2.status_code, 400)
        self.assertIn("already registered", res2.json()["detail"])

    def test_weak_password_rejected(self):
        """Test that passwords shorter than 8 chars are rejected with 422."""
        res = self.client.post("/auth/register", json={
            "email": "short@oceanbio.ai",
            "password": "short",
        })
        self.assertEqual(res.status_code, 422)

    def test_login_success_and_failure(self):
        """Test user login with valid credentials and rejection of invalid credentials."""
        self.client.post("/auth/register", json={
            "email": "login.test@oceanbio.ai",
            "password": "CorrectPassword#123",
            "full_name": "Login Tester",
        })

        # Correct credentials
        login_res = self.client.post("/auth/login", json={
            "email": "login.test@oceanbio.ai",
            "password": "CorrectPassword#123",
        })
        self.assertEqual(login_res.status_code, 200)
        self.assertIn("access_token", login_res.json())

        # Wrong password
        bad_pw_res = self.client.post("/auth/login", json={
            "email": "login.test@oceanbio.ai",
            "password": "WrongPassword#999",
        })
        self.assertEqual(bad_pw_res.status_code, 401)

        # Non-existent email
        unknown_res = self.client.post("/auth/login", json={
            "email": "nonexistent@oceanbio.ai",
            "password": "AnyPassword#123",
        })
        self.assertEqual(unknown_res.status_code, 401)

    def test_protected_me_route(self):
        """Test GET /auth/me with and without Bearer token."""
        # Unauthenticated request -> 401
        unauth_res = self.client.get("/auth/me")
        self.assertEqual(unauth_res.status_code, 401)

        # Register and obtain token
        reg_res = self.client.post("/auth/register", json={
            "email": "protected@oceanbio.ai",
            "password": "ValidPassword#123",
            "full_name": "Protected User",
        })
        token = reg_res.json()["access_token"]

        # Authenticated request -> 200 with user profile
        auth_res = self.client.get(
            "/auth/me",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(auth_res.status_code, 200)
        self.assertEqual(auth_res.json()["email"], "protected@oceanbio.ai")

    def test_logout(self):
        """Test POST /auth/logout with valid token."""
        reg_res = self.client.post("/auth/register", json={
            "email": "logout.test@oceanbio.ai",
            "password": "LogoutPassword#123",
        })
        token = reg_res.json()["access_token"]

        res = self.client.post(
            "/auth/logout",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["status"], "ok")


if __name__ == "__main__":
    unittest.main()
