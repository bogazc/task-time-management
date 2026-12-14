import os
import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def admin_headers(client: TestClient) -> dict[str, str]:
    email = os.environ.get("BOOTSTRAP_ADMIN_EMAIL", "admin@tasktime.com")
    password_file = os.environ["BOOTSTRAP_ADMIN_PASSWORD_FILE"]
    with open(password_file, encoding="utf-8") as f:
        password = f.read().strip()

    res = client.post("/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, f"Logowanie admina nie powiodlo sie: {res.text}"
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}