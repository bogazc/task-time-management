import pytest
from fastapi.testclient import TestClient


#AUTH & SECURITY

def test_protected_endpoint_requires_auth(client: TestClient):
    res = client.get("/clients")
    assert res.status_code == 401


def test_login_invalid_password(client: TestClient):
    res = client.post(
        "/auth/login",
        json={"email": "admin@tasktime.com", "password": "ZleHaslo123456!"},
    )
    assert res.status_code == 401


def test_refresh_token_rotation_and_reuse_protection(client: TestClient):
    #osobny user do testu rotacji tokenow
    email = "refresh_user@tasktime.com"
    password = "RefreshUserPass123!"

    #tutaj test na adminie
    import os
    with open(os.environ["BOOTSTRAP_ADMIN_PASSWORD_FILE"], encoding="utf-8") as f:
        admin_pass = f.read().strip()

    login = client.post(
        "/auth/login",
        json={"email": "admin@tasktime.com", "password": admin_pass},
    )
    assert login.status_code == 200
    old_refresh = login.json()["refresh_token"]

    #pierwsze odswiezenie powinno zadzialac
    refreshed = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != old_refresh

    #kolejne uzycie starego refresh tokena i musi zostac zablokowane (401)
    reused = client.post("/auth/refresh", json={"refresh_token": old_refresh})
    assert reused.status_code == 401


#CLIENTS

def test_clients_crud_flow(client: TestClient, admin_headers: dict[str, str]):
    create_res = client.post(
        "/clients",
        json={
            "company_name": "Acme Corp",
            "contact_person": "Jan Kowalski",
            "contact_email": "jan@acme.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    assert create_res.status_code == 201
    client_id = create_res.json()["client_id"]

    get_res = client.get(f"/clients/{client_id}", headers=admin_headers)
    assert get_res.status_code == 200
    assert get_res.json()["company_name"] == "Acme Corp"

    patch_res = client.patch(
        f"/clients/{client_id}",
        json={"status": "LEAD"},
        headers=admin_headers,
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["status"] == "LEAD"

    #puste body w PATCH powinno dac 422
    empty_patch = client.patch(f"/clients/{client_id}", json={}, headers=admin_headers)
    assert empty_patch.status_code == 422


def test_get_nonexistent_client_returns_404(client: TestClient, admin_headers: dict[str, str]):
    res = client.get("/clients/999999", headers=admin_headers)
    assert res.status_code == 404


#EMPLOYEES & TECHNOLOGIES
@pytest.mark.xfail(reason="BUG: MissingGreenlet na employee.skills po commit w POST /auth/register")
def test_register_employee_and_admin_cannot_deactivate_self(
    client: TestClient, admin_headers: dict[str, str]
):
    reg = client.post(
        "/auth/register",
        json={
            "email": "dev1@tasktime.com",
            "password": "DevPassword1234!",
            "first_name": "Anna",
            "last_name": "Nowak",
            "system_role": "DEVELOPER",
            "hourly_rate": "120.50",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert reg.status_code == 201

    #duplikat maila -> 409 Conflict
    dup = client.post(
        "/auth/register",
        json={
            "email": "dev1@tasktime.com",
            "password": "DevPassword1234!",
            "first_name": "Anna",
            "last_name": "Nowak",
            "system_role": "DEVELOPER",
            "hourly_rate": "120.50",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert dup.status_code == 409

    #admin nie moze dezaktywowac samego siebie -> 409
    emps = client.get("/employees", headers=admin_headers).json()
    admin_id = next(e["employee_id"] for e in emps if e["email"] == "admin@tasktime.com")
    deact = client.patch(
        f"/employees/{admin_id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deact.status_code == 409


def test_technologies_seeded_and_listed(client: TestClient, admin_headers: dict[str, str]):
    res = client.get("/technologies", headers=admin_headers)
    assert res.status_code == 200
    assert len(res.json()) > 0


#PROJECTS

def test_projects_create_and_assign_member(client: TestClient, admin_headers: dict[str, str]):
    c_res = client.post(
        "/clients",
        json={
            "company_name": "Project Client",
            "contact_person": "Ewa",
            "contact_email": "ewa@proj.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    client_id = c_res.json()["client_id"]

    emps = client.get("/employees", headers=admin_headers).json()
    admin_id = next(e["employee_id"] for e in emps if e["email"] == "admin@tasktime.com")

    p_res = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": admin_id,
            "name": "Nowy System",
            "complexity_level": "MEDIUM",
            "estimated_hours": "100.00",
            "deadline": "2027-06-01",
            "status": "PLANNING",
        },
        headers=admin_headers,
    )
    assert p_res.status_code == 201
    project_id = p_res.json()["project_id"]

    #dodanie czlonka projektu
    m_res = client.post(
        f"/projects/{project_id}/members",
        json={
            "employee_id": admin_id,
            "project_role": "TECH_LEAD",
            "allocation_percentage": 50,
        },
        headers=admin_headers,
    )
    assert m_res.status_code == 201

    #usuniecie czlonka projektu
    del_res = client.delete(
        f"/projects/{project_id}/members/{admin_id}",
        headers=admin_headers,
    )
    assert del_res.status_code == 204


#EXPLOITS / KNOWN BUGS (xfail dopoki nie zostana naprawione)

@pytest.mark.xfail(reason="BUG: brak max_length=100 na email w RegisterEmployeeRequest powoduje 500")
def test_exploit_email_over_100_chars(client: TestClient, admin_headers: dict[str, str]):
    res = client.post(
        "/auth/register",
        json={
            "email": ("a" * 95) + "@test.com",
            "password": "Password123456!",
            "first_name": "Jan",
            "last_name": "Kowalski",
            "system_role": "DEVELOPER",
            "hourly_rate": "100.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert res.status_code == 422


@pytest.mark.xfail(reason="BUG: brak gornego limitu int32 w Path() powoduje 500 w asyncpg")
def test_exploit_int32_overflow(client: TestClient, admin_headers: dict[str, str]):
    res = client.get("/clients/9999999999999999999", headers=admin_headers)
    assert res.status_code in (404, 422)


@pytest.mark.xfail(reason="BUG: GET /technologies wymaga ADMIN zamiast ADMIN/PM")
def test_exploit_pm_can_list_technologies(client: TestClient, admin_headers: dict[str, str]):
    pm_email = "pm_ci@tasktime.com"
    pm_pass = "PmPassword12345!"
    client.post(
        "/auth/register",
        json={
            "email": pm_email,
            "password": pm_pass,
            "first_name": "Piotr",
            "last_name": "PM",
            "system_role": "PM",
            "hourly_rate": "150.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    login = client.post("/auth/login", json={"email": pm_email, "password": pm_pass})
    pm_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    res = client.get("/technologies", headers=pm_headers)
    assert res.status_code == 200