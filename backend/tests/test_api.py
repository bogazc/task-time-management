from datetime import date, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.models.employees import Technology
from app.models.tasks import Task
from app.routers.task_helpers import task_response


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


def test_task_response_includes_required_technology_guidelines():
    technology = Technology(
        technology_id=7,
        name="Python",
        category="BACKEND",
        recommendation_guidelines="Prefer type-safe interfaces.",
    )
    task = Task(
        task_id=12,
        project_id=3,
        parent_task_id=None,
        required_technology_id=technology.technology_id,
        required_technology=technology,
        title="Build API",
        description=None,
        acceptance_criteria=None,
        status="TODO",
        start_date=date(2026, 1, 10),
        deadline=date(2026, 1, 15),
        estimated_hours=Decimal("4.00"),
    )

    response = task_response(task, [])

    assert response.required_technology_guidelines == (
        "Prefer type-safe interfaces."
    )


def test_meetings_can_be_filtered_by_time_range(
    client: TestClient,
    admin_headers: dict[str, str],
):
    meetings = [
        {
            "title": "Overlaps range start",
            "starts_at": "2027-01-10T09:30:00+00:00",
            "ends_at": "2027-01-10T10:30:00+00:00",
        },
        {
            "title": "Inside range",
            "starts_at": "2027-01-10T10:30:00+00:00",
            "ends_at": "2027-01-10T10:45:00+00:00",
        },
        {
            "title": "At range end",
            "starts_at": "2027-01-10T11:00:00+00:00",
            "ends_at": "2027-01-10T11:30:00+00:00",
        },
    ]
    for meeting in meetings:
        created = client.post(
            "/meetings",
            json=meeting,
            headers=admin_headers,
        )
        assert created.status_code == 201

    filtered = client.get(
        "/meetings",
        params={
            "from": "2027-01-10T11:00:00+01:00",
            "to": "2027-01-10T12:00:00+01:00",
        },
        headers=admin_headers,
    )

    assert filtered.status_code == 200
    assert {meeting["title"] for meeting in filtered.json()} == {
        "Overlaps range start",
        "Inside range",
    }
    invalid_range = client.get(
        "/meetings",
        params={
            "from": "2027-01-10T12:00:00+01:00",
            "to": "2027-01-10T11:00:00+01:00",
        },
        headers=admin_headers,
    )
    assert invalid_range.status_code == 422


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
            "acceptance_criteria": "The API returns a valid response.",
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
    assert (
        created.json()["acceptance_criteria"]
        == "The API returns a valid response."
    )

    # Lista zadan projektu i pobranie pojedynczego zadania
    listed = client.get(f"/projects/{project_id}/tasks", headers=admin_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = client.get(f"/tasks/{task_id}", headers=admin_headers)
    assert fetched.status_code == 200
    assert fetched.json()["title"] == "Build API"
    assert (
        fetched.json()["acceptance_criteria"]
        == "The API returns a valid response."
    )

    criteria_update = client.patch(
        f"/tasks/{task_id}",
        json={"acceptance_criteria": "The response includes task details."},
        headers=admin_headers,
    )
    assert criteria_update.status_code == 200
    assert (
        criteria_update.json()["acceptance_criteria"]
        == "The response includes task details."
    )
    criteria_clear = client.patch(
        f"/tasks/{task_id}",
        json={"acceptance_criteria": None},
        headers=admin_headers,
    )
    assert criteria_clear.status_code == 200
    assert criteria_clear.json()["acceptance_criteria"] is None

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


def test_pm_can_create_and_update_technologies(
    client: TestClient, admin_headers: dict[str, str]
):
    pm_reg = client.post(
        "/auth/register",
        json={
            "email": "pm-tech-crud@tasktime.com",
            "password": "PmPassword1234!",
            "first_name": "Piotr",
            "last_name": "Kierownik",
            "system_role": "PM",
            "hourly_rate": "160.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert pm_reg.status_code == 201
    pm_login = client.post(
        "/auth/login",
        json={"email": "pm-tech-crud@tasktime.com", "password": "PmPassword1234!"},
    )
    assert pm_login.status_code == 200
    pm_headers = {"Authorization": f"Bearer {pm_login.json()['access_token']}"}

    created = client.post(
        "/technologies",
        json={
            "name": "Elixir",
            "category": "BACKEND",
            "recommendation_guidelines": "Use Phoenix for real-time apps.",
        },
        headers=pm_headers,
    )
    assert created.status_code == 201
    tech_id = created.json()["technology_id"]

    updated = client.patch(
        f"/technologies/{tech_id}",
        json={"recommendation_guidelines": "Updated PM guidelines."},
        headers=pm_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["recommendation_guidelines"] == "Updated PM guidelines."

    deleted = client.delete(f"/technologies/{tech_id}", headers=pm_headers)
    assert deleted.status_code == 204
    assert (
        client.delete(f"/technologies/{tech_id}", headers=pm_headers).status_code == 404
    )


def test_employee_can_manage_own_skills_and_me_includes_email_and_skills(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_email = "dev-self-skills@tasktime.com"
    dev_reg = client.post(
        "/auth/register",
        json={
            "email": dev_email,
            "password": "DevPassword1234!",
            "first_name": "Maria",
            "last_name": "Dev",
            "system_role": "DEVELOPER",
            "hourly_rate": "130.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert dev_reg.status_code == 201
    dev_login = client.post(
        "/auth/login",
        json={"email": dev_email, "password": "DevPassword1234!"},
    )
    assert dev_login.status_code == 200
    dev_headers = {"Authorization": f"Bearer {dev_login.json()['access_token']}"}

    # Pracownik moze odczytac katalog technologii (potrzebne do wyboru kompetencji)
    tech_list = client.get("/technologies", headers=dev_headers)
    assert tech_list.status_code == 200
    tech_id = tech_list.json()[0]["technology_id"]

    # Pracownik NIE moze tworzyc ani edytowac technologii
    assert (
        client.post(
            "/technologies",
            json={"name": "ForbiddenTech", "category": "BACKEND"},
            headers=dev_headers,
        ).status_code
        == 403
    )
    assert (
        client.patch(
            f"/technologies/{tech_id}",
            json={"recommendation_guidelines": "Nope"},
            headers=dev_headers,
        ).status_code
        == 403
    )

    # Nieistniejaca technologia zwraca 422
    assert (
        client.put(
            "/me/skills",
            json={"skills": [{"technology_id": 999999, "proficiency_level": 3}]},
            headers=dev_headers,
        ).status_code
        == 422
    )

    # Ustawienie i odczyt wlasnych kompetencji
    saved = client.put(
        "/me/skills",
        json={"skills": [{"technology_id": tech_id, "proficiency_level": 4}]},
        headers=dev_headers,
    )
    assert saved.status_code == 200
    assert len(saved.json()) == 1
    assert saved.json()[0]["technology_id"] == tech_id
    assert saved.json()[0]["proficiency_level"] == 4

    listed = client.get("/me/skills", headers=dev_headers)
    assert listed.status_code == 200
    assert len(listed.json()) == 1
    assert listed.json()[0]["technology_id"] == tech_id

    me = client.get("/auth/me", headers=dev_headers)
    assert me.status_code == 200
    assert me.json()["email"] == dev_email
    assert len(me.json()["skills"]) == 1
    assert me.json()["skills"][0]["proficiency_level"] == 4

    # PATCH /me/skills aktualizuje i dodaje kompetencje bez usuwania istniejacych
    second_tech_id = tech_list.json()[1]["technology_id"]
    patched = client.patch(
        "/me/skills",
        json={"skills": [{"technology_id": second_tech_id, "proficiency_level": 5}]},
        headers=dev_headers,
    )
    assert patched.status_code == 200
    assert {s["technology_id"]: s["proficiency_level"] for s in patched.json()} == {
        tech_id: 4,
        second_tech_id: 5,
    }


def test_analyst_crm_clients_and_interactions_full_flow(
    client: TestClient, admin_headers: dict[str, str]
):
    analyst_email = "analyst-crm@tasktime.com"
    analyst_reg = client.post(
        "/auth/register",
        json={
            "email": analyst_email,
            "password": "AnalystPassword123!",
            "first_name": "Ewa",
            "last_name": "Analityk",
            "system_role": "ANALYST",
            "hourly_rate": "140.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert analyst_reg.status_code == 201
    analyst_login = client.post(
        "/auth/login",
        json={"email": analyst_email, "password": "AnalystPassword123!"},
    )
    assert analyst_login.status_code == 200
    analyst_headers = {
        "Authorization": f"Bearer {analyst_login.json()['access_token']}"
    }

    # ANALYST tworzy klienta
    created_client = client.post(
        "/clients",
        json={
            "company_name": "Analyst Client Sp. z o.o.",
            "contact_person": "Adam Nowak",
            "contact_email": "adam@analystclient.pl",
            "status": "ACTIVE",
        },
        headers=analyst_headers,
    )
    assert created_client.status_code == 201
    client_id = created_client.json()["client_id"]

    # ADMIN tworzy projekt dla klienta
    project_res = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "CRM Link Project",
            "complexity_level": "MEDIUM",
            "estimated_hours": "100.00",
            "deadline": (date.today() + timedelta(days=30)).isoformat(),
            "status": "PLANNING",
        },
        headers=admin_headers,
    )
    assert project_res.status_code == 201
    project_id = project_res.json()["project_id"]

    # Nie mozna usunac klienta z przypisanym projektem (409)
    assert (
        client.delete(f"/clients/{client_id}", headers=analyst_headers).status_code
        == 409
    )

    # ANALYST rejestruje CHANGE_REQUEST z wlasna data i powiazaniem z project_id
    custom_dt = "2026-12-01T10:30:00"
    created_interaction = client.post(
        "/client-interactions",
        json={
            "interaction_type": "CHANGE_REQUEST",
            "notes": "Add CSV export feature.",
            "interaction_date": custom_dt,
            "project_id": project_id,
            "client_ids": [client_id],
            "participant_employee_ids": [analyst_reg.json()["employee_id"]],
        },
        headers=analyst_headers,
    )
    assert created_interaction.status_code == 201
    interaction = created_interaction.json()
    interaction_id = interaction["interaction_id"]
    assert interaction["project_id"] == project_id
    assert interaction["interaction_date"].startswith(custom_dt)

    # Filtrowanie interakcji po project_id
    filtered = client.get(
        f"/client-interactions?project_id={project_id}",
        headers=analyst_headers,
    )
    assert filtered.status_code == 200
    assert any(i["interaction_id"] == interaction_id for i in filtered.json())

    # Edycja i usuniecie interakcji
    updated_interaction = client.patch(
        f"/client-interactions/{interaction_id}",
        json={"notes": "Updated CR notes.", "project_id": None},
        headers=analyst_headers,
    )
    assert updated_interaction.status_code == 200
    assert updated_interaction.json()["notes"] == "Updated CR notes."
    assert updated_interaction.json()["project_id"] is None

    assert (
        client.delete(
            f"/client-interactions/{interaction_id}",
            headers=analyst_headers,
        ).status_code
        == 204
    )

    # Usuniecie klienta bez projektow
    temp_client = client.post(
        "/clients",
        json={
            "company_name": "Temp Client",
            "contact_person": "Jan Temp",
            "contact_email": "jan@temp.pl",
            "status": "LEAD",
        },
        headers=analyst_headers,
    )
    assert temp_client.status_code == 201
    assert (
        client.delete(
            f"/clients/{temp_client.json()['client_id']}",
            headers=analyst_headers,
        ).status_code
        == 204
    )


def test_rf10_rf11_rf12_allocation_tech_url_and_analyst_tasks(
    client: TestClient, admin_headers: dict[str, str]
):
    tech_id = client.get("/technologies", headers=admin_headers).json()[0][
        "technology_id"
    ]

    # Zarejestruj dewelopera i analityka
    dev_res = client.post(
        "/auth/register",
        json={
            "email": "dev-rf10-12@tasktime.com",
            "password": "DevPassword1234!",
            "first_name": "Jan",
            "last_name": "Dev",
            "system_role": "DEVELOPER",
            "hourly_rate": "120.00",
            "skills": [{"technology_id": tech_id, "proficiency_level": 4}],
        },
        headers=admin_headers,
    )
    assert dev_res.status_code == 201
    dev_id = dev_res.json()["employee_id"]
    dev_token = client.post(
        "/auth/login",
        json={"email": "dev-rf10-12@tasktime.com", "password": "DevPassword1234!"},
    ).json()["access_token"]
    dev_headers = {"Authorization": f"Bearer {dev_token}"}

    analyst_res = client.post(
        "/auth/register",
        json={
            "email": "analyst-rf12@tasktime.com",
            "password": "AnalystPassword123!",
            "first_name": "Katarzyna",
            "last_name": "Analityk",
            "system_role": "ANALYST",
            "hourly_rate": "135.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert analyst_res.status_code == 201
    analyst_token = client.post(
        "/auth/login",
        json={"email": "analyst-rf12@tasktime.com", "password": "AnalystPassword123!"},
    ).json()["access_token"]
    analyst_headers = {"Authorization": f"Bearer {analyst_token}"}

    client_id = client.post(
        "/clients",
        json={
            "company_name": "RF10 Client",
            "contact_person": "Klient Test",
            "contact_email": "klient@rf10.pl",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    ).json()["client_id"]

    start_date = date.today().isoformat()
    deadline = (date.today() + timedelta(days=30)).isoformat()
    project_id = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "RF10-12 Project",
            "complexity_level": "HIGH",
            "estimated_hours": "200.00",
            "start_date": start_date,
            "deadline": deadline,
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    # Przypisz dewelopera na 60%
    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": dev_id,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 60,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    # RF-10: competency-search zwraca alokacje i filtruje po min_available_allocation
    found_ok = client.get(
        f"/employees/competency-search?technology_ids={tech_id}&min_available_allocation=40",
        headers=admin_headers,
    )
    assert found_ok.status_code == 200
    dev_entry = next((e for e in found_ok.json() if e["employee_id"] == dev_id), None)
    assert dev_entry is not None
    assert dev_entry["current_allocation_percentage"] == 60
    assert dev_entry["available_allocation_percentage"] == 40

    found_none = client.get(
        f"/employees/competency-search?technology_ids={tech_id}&min_available_allocation=50",
        headers=admin_headers,
    )
    assert found_none.status_code == 200
    assert all(e["employee_id"] != dev_id for e in found_none.json())

    # RF-11: reference_url oraz odczyt dla czlonka zespolu (DEV), 403 dla spoza zespolu
    rec_res = client.post(
        f"/projects/{project_id}/technologies",
        json={
            "technology_id": tech_id,
            "architect_notes": "Main backend stack",
            "reference_url": "https://slack.example.com/channels/rf10-12",
        },
        headers=admin_headers,
    )
    assert rec_res.status_code == 201
    assert (
        rec_res.json()["reference_url"] == "https://slack.example.com/channels/rf10-12"
    )

    dev_techs = client.get(
        f"/projects/{project_id}/technologies", headers=dev_headers
    )
    assert dev_techs.status_code == 200
    assert len(dev_techs.json()) == 1
    assert (
        dev_techs.json()[0]["reference_url"]
        == "https://slack.example.com/channels/rf10-12"
    )

    assert (
        client.get(
            f"/projects/{project_id}/technologies", headers=analyst_headers
        ).status_code
        == 403
    )

    # RF-12: ANALYST moze tworzyc, odczytywac, edytowac i usuwac zadania
    task_res = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Analyst Task",
            "acceptance_criteria": "All checks pass.",
            "start_date": start_date,
            "deadline": deadline,
            "estimated_hours": "8.00",
        },
        headers=analyst_headers,
    )
    assert task_res.status_code == 201
    task_id = task_res.json()["task_id"]
    assert task_res.json()["acceptance_criteria"] == "All checks pass."
    assert (
        client.get(f"/tasks/{task_id}", headers=analyst_headers).status_code == 200
    )
    assert (
        client.patch(
            f"/tasks/{task_id}",
            json={"title": "Analyst Task Updated"},
            headers=analyst_headers,
        ).status_code
        == 200
    )
    assert (
        client.delete(f"/tasks/{task_id}", headers=analyst_headers).status_code
        == 204
    )


def test_rf13_rf14_rf15_subtasks_pool_and_review_workflow(
    client: TestClient, admin_headers: dict[str, str]
):
    tech_id = client.get("/technologies", headers=admin_headers).json()[0][
        "technology_id"
    ]

    dev_res = client.post(
        "/auth/register",
        json={
            "email": "dev-rf13-15@tasktime.com",
            "password": "DevPassword1234!",
            "first_name": "Tomasz",
            "last_name": "Dev",
            "system_role": "DEVELOPER",
            "hourly_rate": "125.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert dev_res.status_code == 201
    dev_id = dev_res.json()["employee_id"]
    dev_token = client.post(
        "/auth/login",
        json={"email": "dev-rf13-15@tasktime.com", "password": "DevPassword1234!"},
    ).json()["access_token"]
    dev_headers = {"Authorization": f"Bearer {dev_token}"}

    client_id = client.post(
        "/clients",
        json={
            "company_name": "RF13 Client",
            "contact_person": "Janusz Klient",
            "contact_email": "janusz@rf13.pl",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    ).json()["client_id"]

    start_date = date.today().isoformat()
    deadline = (date.today() + timedelta(days=30)).isoformat()
    project_id = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "RF13-15 Project",
            "complexity_level": "MEDIUM",
            "estimated_hours": "80.00",
            "start_date": start_date,
            "deadline": deadline,
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": dev_id,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 50,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    parent_task_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Main Task",
            "required_technology_id": tech_id,
            "start_date": start_date,
            "deadline": deadline,
            "estimated_hours": "20.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    # RF-13: DEV moze utworzyc podzadanie (limit 1 poziomu zagniezdzenia)
    subtask_res = client.post(
        f"/tasks/{parent_task_id}/subtasks",
        json={
            "title": "Dev Subtask",
            "start_date": start_date,
            "deadline": deadline,
            "estimated_hours": "5.00",
        },
        headers=dev_headers,
    )
    assert subtask_res.status_code == 201
    subtask_id = subtask_res.json()["task_id"]

    # 2. poziom zagniezdzenia jest zablokowany (422)
    assert (
        client.post(
            f"/tasks/{subtask_id}/subtasks",
            json={
                "title": "Nested Subtask",
                "start_date": start_date,
                "deadline": deadline,
                "estimated_hours": "2.00",
            },
            headers=dev_headers,
        ).status_code
        == 422
    )

    # RF-14: filtrowanie puli wolnych zadan po technologii, claim, unclaim
    available = client.get(
        f"/me/tasks/available?project_id={project_id}&required_technology_id={tech_id}",
        headers=dev_headers,
    )
    assert available.status_code == 200
    assert [t["task_id"] for t in available.json()] == [parent_task_id]

    claimed = client.post(f"/me/tasks/{subtask_id}/claim", headers=dev_headers)
    assert claimed.status_code == 200
    assert claimed.json()["employee_ids"] == [dev_id]

    unclaimed = client.post(f"/me/tasks/{subtask_id}/unclaim", headers=dev_headers)
    assert unclaimed.status_code == 200
    assert unclaimed.json()["employee_ids"] == []
    assert unclaimed.json()["status"] == "BACKLOG"

    # Ponowne pobranie i przejscie do IN_PROGRESS
    assert (
        client.post(f"/me/tasks/{subtask_id}/claim", headers=dev_headers).status_code
        == 200
    )
    assert (
        client.patch(
            f"/me/tasks/{subtask_id}/status",
            json={"status": "TODO"},
            headers=dev_headers,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/me/tasks/{subtask_id}/status",
            json={"status": "IN_PROGRESS"},
            headers=dev_headers,
        ).status_code
        == 200
    )

    # RF-15: DEV zglasza wykonanie zadania do akceptacji (IN_PROGRESS -> REVIEW)
    submitted = client.post(
        f"/me/tasks/{subtask_id}/submit-review",
        json={"comment": "Ready for QA check."},
        headers=dev_headers,
    )
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "REVIEW"
    assert submitted.json()["review_requested_by_id"] == dev_id
    assert submitted.json()["review_requested_at"] is not None
    assert submitted.json()["review_notes"] == "Ready for QA check."

    # DEV NIE moze samodzielnie zatwierdzic zadania jako DONE (403)
    assert (
        client.patch(
            f"/me/tasks/{subtask_id}/status",
            json={"status": "DONE"},
            headers=dev_headers,
        ).status_code
        == 403
    )

    # Kierownik / ADMIN odrzuca wykonanie (REVIEW -> IN_PROGRESS)
    rejected = client.post(
        f"/tasks/{subtask_id}/review/reject",
        json={"comment": "Missing edge-case handling."},
        headers=admin_headers,
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "IN_PROGRESS"
    assert rejected.json()["reviewed_by_id"] == 1
    assert rejected.json()["review_notes"] == "Missing edge-case handling."

    # DEV poprawia i ponownie wysyla do akceptacji, ADMIN zatwierdza (REVIEW -> DONE)
    assert (
        client.post(
            f"/me/tasks/{subtask_id}/submit-review",
            json={"comment": "Fixed edge case."},
            headers=dev_headers,
        ).status_code
        == 200
    )
    approved = client.post(
        f"/tasks/{subtask_id}/review/approve",
        json={"comment": "Looks good."},
        headers=admin_headers,
    )
    assert approved.status_code == 200
    assert approved.json()["status"] == "DONE"
    assert approved.json()["reviewed_by_id"] == 1
    assert approved.json()["reviewed_at"] is not None
    assert approved.json()["review_notes"] == "Looks good."


def test_rf16_rf17_rf18_architect_notes_pm_timelogs_and_filters(
    client: TestClient, admin_headers: dict[str, str]
):
    tech_id = client.get("/technologies", headers=admin_headers).json()[0][
        "technology_id"
    ]

    pm_res = client.post(
        "/auth/register",
        json={
            "email": "pm-rf16-18@tasktime.com",
            "password": "PmPassword1234!",
            "first_name": "Marek",
            "last_name": "Manager",
            "system_role": "PM",
            "hourly_rate": "170.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert pm_res.status_code == 201
    pm_id = pm_res.json()["employee_id"]
    pm_token = client.post(
        "/auth/login",
        json={"email": "pm-rf16-18@tasktime.com", "password": "PmPassword1234!"},
    ).json()["access_token"]
    pm_headers = {"Authorization": f"Bearer {pm_token}"}

    client_id = client.post(
        "/clients",
        json={
            "company_name": "RF16 Client",
            "contact_person": "Anna Klient",
            "contact_email": "anna@rf16.pl",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    ).json()["client_id"]

    start_date = date.today().isoformat()
    deadline = (date.today() + timedelta(days=30)).isoformat()
    project_id = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": pm_id,
            "name": "RF16-18 Project",
            "complexity_level": "MEDIUM",
            "estimated_hours": "60.00",
            "start_date": start_date,
            "deadline": deadline,
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": pm_id,
                "project_role": "TECH_LEAD",
                "allocation_percentage": 40,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    assert (
        client.post(
            f"/projects/{project_id}/technologies",
            json={
                "technology_id": tech_id,
                "architect_notes": "Follow clean architecture guidelines.",
                "reference_url": "https://docs.example.com/arch",
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    # RF-16: zadanie zawiera project_technology_architect_notes i reference_url
    task_res = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "PM Task",
            "employee_ids": [pm_id],
            "required_technology_id": tech_id,
            "status": "BACKLOG",
            "start_date": start_date,
            "deadline": deadline,
            "estimated_hours": "10.00",
        },
        headers=pm_headers,
    )
    assert task_res.status_code == 201
    task_data = task_res.json()
    task_id = task_data["task_id"]
    assert (
        task_data["project_technology_architect_notes"]
        == "Follow clean architecture guidelines."
    )
    assert (
        task_data["project_technology_reference_url"]
        == "https://docs.example.com/arch"
    )

    # RF-17: blokada logowania w BACKLOG (409) oraz w przyszlosci (422)
    assert (
        client.post(
            "/me/time-logs",
            json={
                "task_id": task_id,
                "work_date": start_date,
                "hours_spent": "2.00",
                "work_description": "Should fail in backlog",
            },
            headers=pm_headers,
        ).status_code
        == 409
    )

    assert (
        client.patch(
            f"/me/tasks/{task_id}/status",
            json={"status": "TODO"},
            headers=pm_headers,
        ).status_code
        == 200
    )
    assert (
        client.patch(
            f"/me/tasks/{task_id}/status",
            json={"status": "IN_PROGRESS"},
            headers=pm_headers,
        ).status_code
        == 200
    )

    future_date = (date.today() + timedelta(days=5)).isoformat()
    assert (
        client.post(
            "/me/time-logs",
            json={
                "task_id": task_id,
                "work_date": future_date,
                "hours_spent": "1.00",
                "work_description": "Future work",
            },
            headers=pm_headers,
        ).status_code
        == 422
    )

    # PM moze zalogowac swoj czas
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    log_today = client.post(
        "/me/time-logs",
        json={
            "task_id": task_id,
            "work_date": start_date,
            "hours_spent": "3.50",
            "work_description": "Architecture review",
        },
        headers=pm_headers,
    )
    assert log_today.status_code == 201
    log_yesterday = client.post(
        "/me/time-logs",
        json={
            "task_id": task_id,
            "work_date": yesterday,
            "hours_spent": "1.50",
            "work_description": "Kickoff planning",
        },
        headers=pm_headers,
    )
    assert log_yesterday.status_code == 201

    # RF-18: filtrowanie /me/time-logs i /tasks/{id}/time-logs
    filtered_me = client.get(
        f"/me/time-logs?from={start_date}&to={start_date}&task_id={task_id}",
        headers=pm_headers,
    )
    assert filtered_me.status_code == 200
    assert len(filtered_me.json()) == 1
    assert filtered_me.json()[0]["time_log_id"] == log_today.json()["time_log_id"]

    assert (
        client.get(
            f"/me/time-logs?from={start_date}&to={yesterday}",
            headers=pm_headers,
        ).status_code
        == 422
    )

    filtered_task = client.get(
        f"/tasks/{task_id}/time-logs?from={yesterday}&to={yesterday}&employee_id={pm_id}",
        headers=pm_headers,
    )
    assert filtered_task.status_code == 200
    assert len(filtered_task.json()) == 1
    assert filtered_task.json()[0]["time_log_id"] == log_yesterday.json()["time_log_id"]


def test_project_report_period_filter_me_projects_and_change_password(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_email = "dev-me-projects@tasktime.com"
    old_password = "OldDevPassword123!"
    new_password = "NewDevPassword456!"
    dev_res = client.post(
        "/auth/register",
        json={
            "email": dev_email,
            "password": old_password,
            "first_name": "Ewa",
            "last_name": "Dev",
            "system_role": "DEVELOPER",
            "hourly_rate": "100.00",
            "skills": [],
        },
        headers=admin_headers,
    )
    assert dev_res.status_code == 201
    dev_id = dev_res.json()["employee_id"]

    dev_login = client.post(
        "/auth/login",
        json={"email": dev_email, "password": old_password},
    )
    assert dev_login.status_code == 200
    old_headers = {"Authorization": f"Bearer {dev_login.json()['access_token']}"}

    client_id = client.post(
        "/clients",
        json={
            "company_name": "Report Filter Client",
            "contact_person": "Jan Klient",
            "contact_email": "jan@reportfilter.pl",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    ).json()["client_id"]

    today = date.today()
    yesterday = today - timedelta(days=1)
    deadline = today + timedelta(days=30)
    project_id = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": 1,
            "name": "Filtered Report Project",
            "complexity_level": "LOW",
            "estimated_hours": "40.00",
            "start_date": yesterday.isoformat(),
            "deadline": deadline.isoformat(),
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    ).json()["project_id"]

    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": dev_id,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 50,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    # GET /me/projects zwraca projekt dla dewelopera
    my_projects = client.get("/me/projects", headers=old_headers)
    assert my_projects.status_code == 200
    assert [p["project_id"] for p in my_projects.json()] == [project_id]
    assert my_projects.json()[0]["name"] == "Filtered Report Project"

    # Zadanie i dwa wpisy czasu (wczoraj: 2h, dzis: 3h)
    task_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Report Task",
            "employee_ids": [dev_id],
            "status": "IN_PROGRESS",
            "start_date": yesterday.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "10.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    assert (
        client.post(
            "/me/time-logs",
            json={
                "task_id": task_id,
                "work_date": yesterday.isoformat(),
                "hours_spent": "2.00",
                "work_description": "Day 1",
            },
            headers=old_headers,
        ).status_code
        == 201
    )
    assert (
        client.post(
            "/me/time-logs",
            json={
                "task_id": task_id,
                "work_date": today.isoformat(),
                "hours_spent": "3.00",
                "work_description": "Day 2",
            },
            headers=old_headers,
        ).status_code
        == 201
    )

    # GET /reports/projects/{id}?from=...&to=...
    report_today = client.get(
        f"/reports/projects/{project_id}?from={today.isoformat()}&to={today.isoformat()}",
        headers=admin_headers,
    )
    assert report_today.status_code == 200
    assert Decimal(report_today.json()["actual_hours"]) == Decimal("3.00")
    assert Decimal(report_today.json()["labor_cost"]) == Decimal("300.00")

    assert (
        client.get(
            f"/reports/projects/{project_id}?from={today.isoformat()}&to={yesterday.isoformat()}",
            headers=admin_headers,
        ).status_code
        == 422
    )

    # POST /auth/change-password
    assert (
        client.post(
            "/auth/change-password",
            json={"current_password": "WrongPassword123!", "new_password": new_password},
            headers=old_headers,
        ).status_code
        == 400
    )

    changed = client.post(
        "/auth/change-password",
        json={"current_password": old_password, "new_password": new_password},
        headers=old_headers,
    )
    assert changed.status_code == 200
    new_headers = {"Authorization": f"Bearer {changed.json()['access_token']}"}

    # Stary token uniewazniony, nowy dziala
    assert client.get("/me/projects", headers=old_headers).status_code == 401
    assert client.get("/me/projects", headers=new_headers).status_code == 200

    # Logowanie starym haslem nie dziala, nowym dziala
    assert (
        client.post(
            "/auth/login",
            json={"email": dev_email, "password": old_password},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/auth/login",
            json={"email": dev_email, "password": new_password},
        ).status_code
        == 200
    )
