"""Starts uvicorn and tests all key endpoints, including dataset upload."""
import os
import sys
import time
import requests
import subprocess
from pathlib import Path

backend_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(backend_dir))

from app.core.auth import create_access_token
from app.db.session import SessionLocal
from app.models.user import User


def test_server():
    print("=" * 80)
    print("VERIFYING BACKEND SERVER STARTUP AND ENDPOINTS")
    print("=" * 80)

    # 1. Get a valid user token
    db = SessionLocal()
    user = db.query(User).first()
    db.close()
    if not user:
        print("[ERROR] No user found in database.")
        return False

    token = create_access_token(user_id=user.id, email=user.email, role=getattr(user, "role", "admin") or "admin")
    headers = {"Authorization": f"Bearer {token}"}
    print(f"Using test user: {user.email} (id={user.id})")

    # 2. Start uvicorn as subprocess
    env = os.environ.copy()
    env["PYTHONPATH"] = str(backend_dir)
    env["HF_HUB_OFFLINE"] = "1"
    env["TRANSFORMERS_OFFLINE"] = "1"

    port = 8000
    cmd = [sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)]
    print(f"Starting server: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd,
        cwd=str(backend_dir),
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    base_url = f"http://127.0.0.1:{port}"
    server_ready = False

    try:
        # Wait up to 25 seconds for server to respond
        print("Waiting for server to become responsive...")
        for attempt in range(25):
            time.sleep(1)
            # Check if process died
            if proc.poll() is not None:
                out, _ = proc.communicate()
                print("[FATAL] Uvicorn process terminated unexpectedly!")
                print("Server log output:")
                print(out)
                return False
            try:
                r = requests.get(f"{base_url}/health", timeout=1)
                if r.status_code == 200:
                    server_ready = True
                    print(f"Server is live at attempt {attempt + 1}: {r.json()}")
                    break
            except Exception:
                pass

        if not server_ready:
            print("[ERROR] Server did not become ready within 25s.")
            proc.terminate()
            out, _ = proc.communicate(timeout=5)
            print("Server log output:")
            print(out)
            return False

        # 3. Test /auth/status
        r = requests.get(f"{base_url}/auth/status", timeout=5)
        print(f"GET /auth/status -> {r.status_code}: {r.json()}")
        assert r.status_code == 200

        # 4. Test /analytics/summary
        r = requests.get(f"{base_url}/analytics/summary", headers=headers, timeout=5)
        print(f"GET /analytics/summary -> {r.status_code}: {r.json().get('total_datasets')} datasets, {r.json().get('data_quality_statistics', {}).get('taxonomy_reference_records')} tax refs")
        assert r.status_code == 200

        # 5. Test /datasets list
        r = requests.get(f"{base_url}/datasets", headers=headers, timeout=5)
        print(f"GET /datasets -> {r.status_code}: {r.json().get('total')} datasets")
        assert r.status_code == 200

        # 6. Test /datasets/upload with sample_oceanographic.csv
        sample_path = backend_dir.parent / "data" / "test_samples" / "sample_oceanographic.csv"
        print(f"Testing POST /datasets/upload with {sample_path.name}...")
        with open(sample_path, "rb") as f:
            r = requests.post(
                f"{base_url}/datasets/upload",
                headers=headers,
                files={"file": (sample_path.name, f, "text/csv")},
                data={"dataset_name": "Verified Oceanographic", "data_type": "oceanographic"},
                timeout=30,
            )
        print(f"POST /datasets/upload -> {r.status_code}: {r.text}")
        if r.status_code != 200:
            print("[ERROR] Upload failed!")
            return False

        upload_data = r.json()
        ds_id = upload_data.get("id")
        print(f"Successfully uploaded dataset ID: {ds_id}")

        # 7. Test /datasets/{id}
        r = requests.get(f"{base_url}/datasets/{ds_id}", headers=headers, timeout=5)
        print(f"GET /datasets/{ds_id} -> {r.status_code}: {r.json().get('dataset_name')}")
        assert r.status_code == 200

        # 8. Test /datasets/{id}/observations
        r = requests.get(f"{base_url}/datasets/{ds_id}/observations", headers=headers, timeout=5)
        print(f"GET /datasets/{ds_id}/observations -> {r.status_code}: {r.json().get('total')} observations")
        assert r.status_code == 200

        # 9. Test /integrated/observations
        r = requests.get(f"{base_url}/integrated/observations", headers=headers, timeout=5)
        print(f"GET /integrated/observations -> {r.status_code}: {r.json().get('total')} observations")
        assert r.status_code == 200

        print("=" * 80)
        print("ALL ENDPOINT VERIFICATIONS PASSED CLEANLY!")
        print("=" * 80)
        return True

    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        print("Uvicorn test process terminated.")


if __name__ == "__main__":
    success = test_server()
    if not success:
        sys.exit(1)
