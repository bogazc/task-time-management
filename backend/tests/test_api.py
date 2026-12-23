from datetime import date, timedelta

from fastapi.testclient import TestClient


def test_protected_endpoint_requires_auth(client: TestClient):
    res = client.get("/clients")
    assert res.status_code == 401


def test_login_invalid_password(client: TestClient):
    res = client.post(
        "/auth/login",
        json={"email": "admin@tasktime.com", "password": "WrongPassword123!"},
    )
    assert res.status_code == 401


def test_refresh_token_rotation_and_reuse_protection(client: TestClient):
    login = client.post(
        "/auth/login",
        json={"email": "admin@tasktime.com", "password": "AdminHasloTest123!"},
    )
    assert login.status_code == 200
    rt1 = login.json()["refresh_token"]

    ref1 = client.post("/auth/refresh", json={"refresh_token": rt1})
    assert ref1.status_code == 200
    rt2 = ref1.json()["refresh_token"]
    assert rt2 != rt1

    # Ponowne uzycie starego refresh tokena powinno uniewaznic cala rodzine
    reuse = client.post("/auth/refresh", json={"refresh_token": rt1})
    assert reuse.status_code == 401

    ref2 = client.post("/auth/refresh", json={"refresh_token": rt2})
    assert ref2.status_code == 401


def test_logout_revokes_refresh_and_access_tokens(client: TestClient):
    login = client.post(
        "/auth/login",
        json={"email": "admin@tasktime.com", "password": "AdminHasloTest123!"},
    )
    assert login.status_code == 200
    access_token = login.json()["access_token"]
    refresh_token = login.json()["refresh_token"]
    headers = {"Authorization": f"Bearer {access_token}"}

    assert client.get("/clients", headers=headers).status_code == 200

    logout = client.post("/auth/logout", json={"refresh_token": refresh_token})
    assert logout.status_code == 204

    # Po wylogowaniu ani access token, ani refresh token nie powinny dzialac
    assert client.get("/clients", headers=headers).status_code == 401
    assert client.post("/auth/refresh", json={"refresh_token": refresh_token}).status_code == 401


def test_clients_crud_flow(client: TestClient, admin_headers: dict[str, str]):
    created = client.post(
        "/clients",
        json={
            "company_name": "Acme Corp",
            "contact_person": "Jan Kowalski",
            "contact_email": "jan@acme.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201
    client_id = created.json()["client_id"]

    fetched = client.get(f"/clients/{client_id}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["company_name"] == "Acme Corp"

    updated = client.patch(
        f"/clients/{client_id}",
        json={"status": "INACTIVE"},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "INACTIVE"


def test_get_nonexistent_client_returns_404(
    client: TestClient, admin_headers: dict[str, str]
):
    res = client.get("/clients/999999", headers=admin_headers)
    assert res.status_code == 404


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
    dev_id = reg.json()["employee_id"]

    # Admin nie moze dezaktywowac samego siebie (id=1)
    self_deact = client.patch(
        "/employees/1/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert self_deact.status_code == 409

    # Dezaktywacja innego pracownika powinna zadzialac
    deact = client.patch(
        f"/employees/{dev_id}/status",
        json={"is_active": False},
        headers=admin_headers,
    )
    assert deact.status_code == 200
    assert deact.json()["is_active"] is False


def test_technologies_seeded_and_listed(
    client: TestClient, admin_headers: dict[str, str]
):
    res = client.get("/technologies", headers=admin_headers)
    assert res.status_code == 200
    names = {t["name"] for t in res.json()}
    assert "Python" in names
    assert "PostgreSQL" in names


def test_projects_create_and_assign_member(
    client: TestClient, admin_headers: dict[str, str]
):
    c = client.post(
        "/clients",
        json={
            "company_name": "ProjClient",
            "contact_person": "Ewa",
            "contact_email": "ewa@proj.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    assert c.status_code == 201
    client_id = c.json()["client_id"]

    today = date.today()
    p = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "Internal Portal",
            "complexity_level": "MEDIUM",
            "estimated_hours": "100.00",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=30)).isoformat(),
            "status": "PLANNING",
        },
        headers=admin_headers,
    )
    assert p.status_code == 201
    project_id = p.json()["project_id"]

    m = client.post(
        f"/projects/{project_id}/members",
        json={
            "employee_id": 1,
            "project_role": "TECH_LEAD",
            "allocation_percentage": 50,
        },
        headers=admin_headers,
    )
    assert m.status_code == 201
    assert m.json()["allocation_percentage"] == 50


def test_email_over_100_chars_returns_422(
    client: TestClient, admin_headers: dict[str, str]
):
    long_email = "a" * 95 + "@b.com"  # 101 znakow
    res = client.post(
        "/auth/register",
        json={
            "email": long_email,
            "password": "ValidPassword123!",
            "first_name": "Long",
            "last_name": "Email",
            "system_role": "DEVELOPER",
            "hourly_rate": "100.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert res.status_code == 422


def test_int32_overflow_returns_422(
    client: TestClient, admin_headers: dict[str, str]
):
    res = client.get("/clients/9999999999999999999", headers=admin_headers)
    assert res.status_code == 422


def test_pm_can_list_technologies(
    client: TestClient, admin_headers: dict[str, str]
):
    reg = client.post(
        "/auth/register",
        json={
            "email": "pm@tasktime.com",
            "password": "PmPassword1234!",
            "first_name": "Piotr",
            "last_name": "Manager",
            "system_role": "PM",
            "hourly_rate": "150.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert reg.status_code == 201

    login = client.post(
        "/auth/login",
        json={"email": "pm@tasktime.com", "password": "PmPassword1234!"},
    )
    assert login.status_code == 200
    pm_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    res = client.get("/technologies", headers=pm_headers)
    assert res.status_code == 200


def test_pm_can_search_active_employees_by_competency(
    client: TestClient,
    admin_headers: dict[str, str],
):
    technologies = client.get("/technologies", headers=admin_headers)
    python_id = next(
        technology["technology_id"]
        for technology in technologies.json()
        if technology["name"] == "Python"
    )
    developer = client.post(
        "/auth/register",
        json={
            "email": "competency-dev@tasktime.com",
            "password": "DevPassword1234!",
            "first_name": "Ada",
            "last_name": "Lovelace",
            "system_role": "DEVELOPER",
            "hourly_rate": "120.00",
            "skills": [
                {"technology_id": python_id, "proficiency_level": 4},
            ],
        },
        headers=admin_headers,
    )
    assert developer.status_code == 201

    manager = client.post(
        "/auth/register",
        json={
            "email": "competency-pm@tasktime.com",
            "password": "PmPassword1234!",
            "first_name": "Project",
            "last_name": "Manager",
            "system_role": "PM",
            "hourly_rate": "150.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert manager.status_code == 201
    login = client.post(
        "/auth/login",
        json={
            "email": "competency-pm@tasktime.com",
            "password": "PmPassword1234!",
        },
    )
    assert login.status_code == 200
    pm_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    search = client.get(
        "/employees/competency-search",
        params={
            "technology_ids": [python_id],
            "min_proficiency": 4,
        },
        headers=pm_headers,
    )

    assert search.status_code == 200
    candidates = search.json()
    developer_id = developer.json()["employee_id"]
    assert any(candidate["employee_id"] == developer_id for candidate in candidates)
    matching_candidate = next(
        candidate
        for candidate in candidates
        if candidate["employee_id"] == developer_id
    )
    assert "email" not in matching_candidate
    assert "hourly_rate" not in matching_candidate
    assert client.get("/employees", headers=pm_headers).status_code == 403


def test_extra_fields_forbidden_and_like_escape(
    client: TestClient, admin_headers: dict[str, str]
):
    # extra="forbid" powinien odrzucac nieznane pola
    bad = client.post(
        "/clients",
        json={
            "company_name": "ExtraCo",
            "contact_person": "Adam",
            "contact_email": "adam@extra.com",
            "unknown_field": "hack",
        },
        headers=admin_headers,
    )
    assert bad.status_code == 422

    # Wyszukiwanie samego "%" nie powinno zwracac wszystkich klientow
    client.post(
        "/clients",
        json={
            "company_name": "NormalCo",
            "contact_person": "Ola",
            "contact_email": "ola@normal.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    search_res = client.get("/clients", params={"search": "%"}, headers=admin_headers)
    assert search_res.status_code == 200
    assert search_res.json() == []


def test_project_rejects_inactive_client_and_past_deadline(
    client: TestClient, admin_headers: dict[str, str]
):
    c = client.post(
        "/clients",
        json={
            "company_name": "InactiveCo",
            "contact_person": "Marek",
            "contact_email": "marek@inactive.com",
            "status": "INACTIVE",
        },
        headers=admin_headers,
    )
    assert c.status_code == 201
    inactive_client_id = c.json()["client_id"]

    today = date.today()
    res_inactive = client.post(
        "/projects",
        json={
            "client_id": inactive_client_id,
            "manager_id": 1,
            "name": "Ghost Project",
            "complexity_level": "LOW",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=10)).isoformat(),
        },
        headers=admin_headers,
    )
    assert res_inactive.status_code == 422

    res_past = client.post(
        "/projects",
        json={
            "client_id": inactive_client_id,
            "manager_id": 1,
            "name": "Past Project",
            "complexity_level": "LOW",
            "start_date": (today - timedelta(days=10)).isoformat(),
            "deadline": (today - timedelta(days=1)).isoformat(),
        },
        headers=admin_headers,
    )
    assert res_past.status_code == 422


def test_project_allocation_cannot_exceed_100_percent(
    client: TestClient, admin_headers: dict[str, str]
):
    emp = client.post(
        "/auth/register",
        json={
            "email": "alloc_dev@tasktime.com",
            "password": "AllocPassword123!",
            "first_name": "Jan",
            "last_name": "Alokacja",
            "system_role": "DEVELOPER",
            "hourly_rate": "100.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert emp.status_code == 201
    emp_id = emp.json()["employee_id"]

    c = client.post(
        "/clients",
        json={
            "company_name": "AllocCo",
            "contact_person": "Kasia",
            "contact_email": "kasia@alloc.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    client_id = c.json()["client_id"]
    today = date.today()

    p1 = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "Alloc Project 1",
            "complexity_level": "MEDIUM",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=20)).isoformat(),
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    p2 = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "Alloc Project 2",
            "complexity_level": "MEDIUM",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=20)).isoformat(),
            "status": "PLANNING",
        },
        headers=admin_headers,
    ).json()["project_id"]

    assert (
        client.post(
            f"/projects/{p1}/members",
            json={
                "employee_id": emp_id,
                "project_role": "TECH_LEAD",
                "allocation_percentage": 60,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )


    over = client.post(
        f"/projects/{p2}/members",
        json={
            "employee_id": emp_id,
            "project_role": "BACKEND_DEV",
            "allocation_percentage": 50,
        },
        headers=admin_headers,
    )
    assert over.status_code == 409


def test_tasks_crud_and_member_removal_protection(
    client: TestClient, admin_headers: dict[str, str]
):
    c = client.post(
        "/clients",
        json={
            "company_name": "TaskCo",
            "contact_person": "Tomek",
            "contact_email": "tomek@task.com",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    client_id = c.json()["client_id"]
    today = date.today()

    project_id = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "Task Project",
            "complexity_level": "HIGH",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=30)).isoformat(),
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    # Przypisz admina (id=1) do projektu
    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": 1,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 40,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    project_deadline = today + timedelta(days=30)
    boundary_task = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "employee_ids": [1],
            "title": "Deadline boundary task",
            "start_date": today.isoformat(),
            "deadline": project_deadline.isoformat(),
            "estimated_hours": "8.00",
        },
        headers=admin_headers,
    )
    assert boundary_task.status_code == 201
    assert boundary_task.json()["deadline"] == project_deadline.isoformat()
    assert (
        client.delete(
            f"/tasks/{boundary_task.json()['task_id']}",
            headers=admin_headers,
        ).status_code
        == 204
    )

    bad_date = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "employee_ids": [1],
            "title": "After project deadline",
            "start_date": today.isoformat(),
            "deadline": (project_deadline + timedelta(days=1)).isoformat(),
            "estimated_hours": "8.00",
        },
        headers=admin_headers,
    )
    assert bad_date.status_code == 422

    # Poprawne utworzenie zadania
    created = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "employee_ids": [1],
            "title": "Build API",
            "description": "Implement endpoints",
            "status": "IN_PROGRESS",
            "start_date": today.isoformat(),
            "deadline": (today + timedelta(days=10)).isoformat(),
            "estimated_hours": "16.00",
        },
        headers=admin_headers,
    )
    assert created.status_code == 201
    task_id = created.json()["task_id"]
    assert created.json()["employee_ids"] == [1]

    # Lista zadan projektu i pobranie pojedynczego zadania
    listed = client.get(f"/projects/{project_id}/tasks", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = client.get(f"/tasks/{task_id}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Build API"

    # Nie mozna usunac czlonka projektu, gdy ma niedokonczone zadanie (409)
    blocked_remove = client.delete(
        f"/projects/{project_id}/members/1", headers=admin_headers
    )
    assert blocked_remove.status_code == 409

    # Zakoncz zadanie zgodnie z dozwolonym przeplywem statusow
    review = client.patch(
        f"/tasks/{task_id}",
        json={"status": "REVIEW"},
        headers=admin_headers,
    )
    assert review.status_code == 200
    assert review.json()["status"] == "REVIEW"

    done = client.patch(
        f"/tasks/{task_id}",
        json={"status": "DONE"},
        headers=admin_headers,
    )
    assert done.status_code == 200
    assert done.json()["status"] == "DONE"

    # Po zakonczeniu zadania mozna usunac czlonka z projektu
    ok_remove = client.delete(
        f"/projects/{project_id}/members/1", headers=admin_headers
    )
    assert ok_remove.status_code == 204

    # Usuniecie zadania
    deleted = client.delete(f"/tasks/{task_id}", headers=admin_headers)
    assert deleted.status_code == 204
    assert client.get(f"/tasks/{task_id}", headers=admin_headers).status_code == 404