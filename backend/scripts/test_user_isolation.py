"""End-to-End User Isolation and IDOR Security Verification Test.

Validates:
1. User A starts with 0 datasets, 0 observations, 0 matches, 0 dashboard stats.
2. User A uploads 3 datasets (oceanographic, fisheries, biodiversity).
3. User A dashboard, datasets, observations, matches are populated.
4. User B (different account) sees 0 datasets, 0 observations, 0 matches, 0 dashboard stats.
5. User B cannot access User A's datasets via IDOR (GET /datasets/{id}, GET /datasets/{id}/observations, GET /datasets/{id}/export, DELETE /datasets/{id}) -> all 404.
6. User B cannot access User A's entity matches via IDOR (GET /matches/{id}, GET /matches/{id}/evidence, POST /matches/{id}/verify) -> all 404.
7. User B search returns 0 observations from User A's private data.
8. User B integrated observations returns 0 results.
9. User B uploads 1 dataset (eDNA metadata).
10. User B sees only 1 dataset; User A still sees only 3 datasets.
11. User A cannot access User B's dataset -> 404.
12. All 198 taxonomy reference entries and all user accounts remain 100% intact.
"""

import sys
import os
from pathlib import Path

# Set offline environment before importing sentence-transformers / huggingface
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

# Add backend directory to sys.path
backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from fastapi.testclient import TestClient
from app.main import app
from app.db.session import SessionLocal
from app.models.user import User
from app.models.dataset import Dataset
from app.models.taxonomy_reference import TaxonomyReference
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.entity_match import EntityMatch
from app.core.auth import create_access_token


def run_isolation_verification():
    print("=" * 80)
    print("OCEANBIO: MULTI-USER ISOLATION & IDOR SECURITY VERIFICATION")
    print("=" * 80)

    client = TestClient(app)
    db = SessionLocal()
    user_a = db.query(User).filter(User.id == 2).first()  # kavi@gmail.com
    user_b = db.query(User).filter(User.id == 3).first()  # teja@gmail.com

    assert user_a is not None, "User A (id=2) not found in database"
    assert user_b is not None, "User B (id=3) not found in database"
    print(f"[OK] User A: id={user_a.id}, email={user_a.email}")
    print(f"[OK] User B: id={user_b.id}, email={user_b.email}")

    user_a_id = user_a.id
    user_a_email = user_a.email
    role_a = getattr(user_a, "role", "researcher") or "researcher"

    user_b_id = user_b.id
    user_b_email = user_b.email
    role_b = getattr(user_b, "role", "researcher") or "researcher"

    db.close()

    token_a = create_access_token(user_id=user_a_id, email=user_a_email, role=role_a)
    token_b = create_access_token(user_id=user_b_id, email=user_b_email, role=role_b)

    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Reset any previous test datasets to guarantee initial clean state
    db_clean = SessionLocal()
    db_clean.query(OceanObservation).delete()
    db_clean.query(BiodiversityObservation).delete()
    db_clean.query(EntityMatch).delete()
    db_clean.query(Dataset).delete()
    db_clean.commit()
    db_clean.close()

    try:
        # 2. Check initial clean state for User A
        res = client.get("/api/v1/datasets", headers=headers_a)
        assert res.status_code == 200, f"Failed GET /datasets: {res.text}"
        data = res.json()
        assert data["total"] == 0 and len(data["items"]) == 0, f"User A should start with 0 datasets, got {data['total']}"
        print("[OK] User A initial datasets: 0")

        res = client.get("/api/v1/analytics/summary", headers=headers_a)
        assert res.status_code == 200
        stats = res.json()
        assert stats["total_datasets"] == 0
        assert stats["total_source_observations"] == 0
        assert stats["total_entity_matches"] == 0
        assert stats["data_quality_statistics"]["taxonomy_reference_records"] == 198
        assert stats["data_quality_statistics"]["unique_aphia_ids"] == 198
        print("[OK] User A initial dashboard statistics: 0 datasets, 0 observations, 0 matches (198 WoRMS refs intact)")

        # 3. User A uploads 3 datasets
        sample_dir = backend_dir.parent / "data" / "test_samples"
        files_to_upload_a = [
            ("sample_oceanographic.csv", "Sample Oceanographic Survey", "CalCOFI Hydrographic", "oceanographic"),
            ("sample_fisheries.csv", "Sample Fisheries Survey", "NBFGR Marine Trawl", "fisheries"),
            ("sample_biodiversity.csv", "Sample Biodiversity Occurrences", "OBIS / CMAR Survey", "biodiversity"),
        ]

        user_a_dataset_ids = []
        for filename, ds_name, src, dtype in files_to_upload_a:
            filepath = sample_dir / filename
            assert filepath.exists(), f"File {filepath} does not exist"
            print(f"--> User A uploading: {filename} ({dtype})...")
            with open(filepath, "rb") as f:
                content = f.read()
            res = client.post(
                "/api/v1/datasets/upload",
                headers=headers_a,
                files={"file": (filename, content, "text/csv")},
                data={"dataset_name": ds_name, "source": src, "data_type": dtype},
            )
            assert res.status_code == 200, f"Upload failed for {filename}: {res.status_code} - {res.text}"
            res_data = res.json()
            user_a_dataset_ids.append(res_data["id"])
            print(f"    Uploaded successfully: dataset_id={res_data['id']}, rows={res_data.get('row_count')}")

        print(f"[OK] User A uploaded {len(user_a_dataset_ids)} datasets: {user_a_dataset_ids}")

        # 4. Verify User A now sees 3 datasets and populated stats
        res = client.get("/api/v1/datasets", headers=headers_a)
        assert res.status_code == 200
        data = res.json()
        assert data["total"] == 3 and len(data["items"]) == 3, f"Expected 3 datasets for User A, got {data['total']}"
        print(f"[OK] User A datasets list confirmed: 3 datasets")

        res = client.get("/api/v1/analytics/summary", headers=headers_a)
        assert res.status_code == 200
        stats_a = res.json()
        assert stats_a["total_datasets"] == 3
        assert stats_a["total_source_observations"] > 0
        print(f"[OK] User A summary: {stats_a['total_datasets']} datasets, {stats_a['total_source_observations']} observations, {stats_a['total_entity_matches']} matches")

        # 5. Check User B seeing 0 datasets, 0 observations, 0 matches
        res = client.get("/api/v1/datasets", headers=headers_b)
        assert res.status_code == 200
        data_b = res.json()
        assert data_b["total"] == 0 and len(data_b["items"]) == 0, f"User B saw {data_b['total']} datasets instead of 0!"
        print(f"[OK] User B workspace is completely empty: 0 datasets")

        res = client.get("/api/v1/matches", headers=headers_b)
        assert res.status_code == 200
        matches_b = res.json()
        assert matches_b["total"] == 0 and len(matches_b["items"]) == 0, f"User B saw {matches_b['total']} matches instead of 0!"
        print(f"[OK] User B entity matches: 0")

        res = client.get("/api/v1/analytics/summary", headers=headers_b)
        assert res.status_code == 200
        stats_b = res.json()
        assert stats_b["total_datasets"] == 0
        assert stats_b["total_source_observations"] == 0
        assert stats_b["total_entity_matches"] == 0
        print(f"[OK] User B dashboard statistics: 0 datasets, 0 observations, 0 matches")

        # 6. IDOR Protection Tests: User B attempts to access User A's datasets
        print("--> Testing IDOR protection on User A's datasets...")
        for ds_id in user_a_dataset_ids:
            # Detail
            res = client.get(f"/api/v1/datasets/{ds_id}", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could access GET /datasets/{ds_id} (code {res.status_code})"

            # Observations
            res = client.get(f"/api/v1/datasets/{ds_id}/observations", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could access GET /datasets/{ds_id}/observations (code {res.status_code})"

            # Export
            res = client.get(f"/api/v1/datasets/{ds_id}/export", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could access GET /datasets/{ds_id}/export (code {res.status_code})"

            # Delete
            res = client.delete(f"/api/v1/datasets/{ds_id}", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could delete User A's dataset {ds_id} (code {res.status_code})"

        print("[OK] IDOR protection passed on all dataset endpoints (all returned 404 Not Found)")

        # 7. IDOR Protection Tests on Entity Matches
        res = client.get("/api/v1/matches", headers=headers_a)
        assert res.status_code == 200
        matches_a = res.json()
        if matches_a["total"] > 0:
            match_id = matches_a["items"][0]["id"]
            print(f"--> Testing IDOR protection on User A's match {match_id}...")
            # Match detail
            res = client.get(f"/api/v1/matches/{match_id}", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could access GET /matches/{match_id}"

            # Candidate pair evidence
            res = client.get(f"/api/v1/matches/{match_id}/evidence", headers=headers_b)
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could access GET /matches/{match_id}/evidence"

            # Verify action
            res = client.post(
                f"/api/v1/matches/{match_id}/verify",
                headers=headers_b,
                json={"decision": "CONFIRMED_MATCH", "comments": "Unauthorized verification attempt"},
            )
            assert res.status_code == 404, f"IDOR VULNERABILITY! User B could verify User A's match {match_id}"
            print("[OK] IDOR protection passed on match endpoints (all returned 404 Not Found)")
        else:
            print("[INFO] No matches generated to test match IDOR (0 matches).")

        # 8. User B Search isolation
        # User A has species from sample_biodiversity.csv (e.g., Sardinops sagax or Engraulis mordax or Thunnus albacares)
        res_search_a = client.get("/api/v1/search?q=Sardinops", headers=headers_a)
        assert res_search_a.status_code == 200
        search_a_data = res_search_a.json()
        print(f"[OK] User A search for 'Sardinops' found {search_a_data['total']} items")

        res_search_b = client.get("/api/v1/search?q=Sardinops", headers=headers_b)
        assert res_search_b.status_code == 200
        search_b_data = res_search_b.json()
        # User B should NOT see User A's biodiversity observations or canonical entities
        user_b_obs = [r for r in search_b_data.get("results", []) if r.get("entity_type") in ("observation", "specimen_record")]
        assert len(user_b_obs) == 0, f"User B saw {len(user_b_obs)} private observations of User A!"
        print(f"[OK] User B search isolation verified: saw 0 private observations of User A")

        # 9. User B Integrated Observations isolation
        res_int_b = client.get("/api/v1/integrated/observations", headers=headers_b)
        assert res_int_b.status_code == 200
        int_data_b = res_int_b.json()
        assert int_data_b["total"] == 0 and len(int_data_b["results"]) == 0
        print("[OK] User B integrated observations: 0 (completely isolated)")

        # 10. User B uploads 1 dataset (eDNA metadata)
        print("--> User B uploading: sample_edna.csv (edna)...")
        with open(sample_dir / "sample_edna.csv", "rb") as f:
            content_edna = f.read()
        res = client.post(
            "/api/v1/datasets/upload",
            headers=headers_b,
            files={"file": ("sample_edna.csv", content_edna, "text/csv")},
            data={"dataset_name": "Monterey Bay eDNA Survey", "source": "MBARI eDNA Catalog", "data_type": "biodiversity"},
        )
        assert res.status_code == 200, f"Upload failed for User B: {res.text}"
        user_b_ds_id = res.json()["id"]
        print(f"    User B uploaded dataset_id={user_b_ds_id}")

        # Check User B sees exactly 1 dataset
        res = client.get("/api/v1/datasets", headers=headers_b)
        assert res.status_code == 200
        assert res.json()["total"] == 1
        print("[OK] User B now sees exactly 1 dataset")

        # Check User A still sees exactly 3 datasets
        res = client.get("/api/v1/datasets", headers=headers_a)
        assert res.status_code == 200
        assert res.json()["total"] == 3
        print("[OK] User A still sees exactly 3 datasets")

        # User A IDOR attempt on User B's dataset
        res = client.get(f"/api/v1/datasets/{user_b_ds_id}", headers=headers_a)
        assert res.status_code == 404, f"IDOR! User A could access User B's dataset {user_b_ds_id}"
        print(f"[OK] User A cannot access User B's dataset {user_b_ds_id} (404 Not Found)")

        # 11. Verify WoRMS Reference entries and Users remain intact
        db_check = SessionLocal()
        try:
            tax_count = db_check.query(TaxonomyReference).count()
            assert tax_count == 198, f"Taxonomy reference count corrupted: expected 198, got {tax_count}"
            print(f"[OK] WoRMS Taxonomy Reference entries intact: {tax_count}/198")

            user_count = db_check.query(User).count()
            assert user_count == 7, f"User count corrupted: expected 7, got {user_count}"
            print(f"[OK] User accounts intact: {user_count}/7")
        finally:
            db_check.close()

        print("=" * 80)
        print("ALL USER ISOLATION AND IDOR VERIFICATION TESTS PASSED SUCCESSFULLY!")
        print("=" * 80)

    except Exception as e:
        print("[FAIL] Exception during isolation verification:", e)
        raise


if __name__ == "__main__":
    run_isolation_verification()
