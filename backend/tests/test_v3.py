from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient


def _register_and_login(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    email: str,
    role: str,
    hourly_rate: str = "100.00",
) -> tuple[int, dict[str, str]]:
    password = "TestPassword123!"
    reg = client.post(
        "/auth/register",
        json={
            "email": email,
            "password": password,
            "first_name": role.title(),
            "last_name": "Audit",
            "system_role": role,
            "hourly_rate": hourly_rate,
            "skills": [],
        },
        headers=admin_headers,
    )
    assert reg.status_code == 201, reg.text
    emp_id = reg.json()["employee_id"]

    login = client.post("/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    return emp_id, headers


def _create_client_and_project(
    client: TestClient,
    admin_headers: dict[str, str],
    *,
    name: str,
    manager_id: int = 1,
    days_ahead: int = 20,
) -> tuple[int, int, date, date]:
    c = client.post(
        "/clients",
        json={
            "company_name": f"{name} Client",
            "contact_person": "Jan Testowy",
            "contact_email": f"{name.lower().replace(' ', '')}@audit.pl",
            "status": "ACTIVE",
        },
        headers=admin_headers,
    )
    assert c.status_code == 201, c.text
    client_id = c.json()["client_id"]

    start = date.today()
    deadline = start + timedelta(days=days_ahead)
    p = client.post(
        "/projects",
        json={
            "client_id": client_id,
            "manager_id": manager_id,
            "name": name,
            "complexity_level": "MEDIUM",
            "estimated_hours": "100.00",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "status": "IN_PROGRESS",
        },
        headers=admin_headers,
    )
    assert p.status_code == 201, p.text
    return client_id, p.json()["project_id"], start, deadline


def test_meetings_overlap_and_daily_8h_limit(
    client: TestClient, admin_headers: dict[str, str]
):
    emp_id, _ = _register_and_login(
        client, admin_headers, email="audit-sched-dev@tasktime.com", role="DEVELOPER"
    )

    m1 = client.post(
        "/meetings",
        json={
            "title": "Morning block",
            "starts_at": "2027-03-15T08:00:00+01:00",
            "ends_at": "2027-03-15T12:00:00+01:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert m1.status_code == 201

    # Nakladajace sie spotkanie -> 409
    overlap = client.post(
        "/meetings",
        json={
            "title": "Overlapping meeting",
            "starts_at": "2027-03-15T11:00:00+01:00",
            "ends_at": "2027-03-15T13:00:00+01:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert overlap.status_code == 409

    # Kolejne 4h tego samego dnia (razem 8h) -> OK
    m2 = client.post(
        "/meetings",
        json={
            "title": "Afternoon block",
            "starts_at": "2027-03-15T12:00:00+01:00",
            "ends_at": "2027-03-15T16:00:00+01:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert m2.status_code == 201
    m2_id = m2.json()["meeting_id"]

    # Przekroczenie limitu 8h dziennie (9h) -> 409
    over_limit = client.post(
        "/meetings",
        json={
            "title": "Too much meetings",
            "starts_at": "2027-03-15T16:00:00+01:00",
            "ends_at": "2027-03-15T17:00:00+01:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert over_limit.status_code == 409

    # Po usunieciu drugiego spotkania mozna juz dodac kolejne
    assert client.delete(f"/meetings/{m2_id}", headers=admin_headers).status_code == 204
    m3 = client.post(
        "/meetings",
        json={
            "title": "Now fits",
            "starts_at": "2027-03-15T16:00:00+01:00",
            "ends_at": "2027-03-15T17:00:00+01:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert m3.status_code == 201


def test_employee_schedule_entries_and_access_control(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_a_id, dev_a_headers = _register_and_login(
        client, admin_headers, email="audit-cal-a@tasktime.com", role="DEVELOPER"
    )
    _, dev_b_headers = _register_and_login(
        client, admin_headers, email="audit-cal-b@tasktime.com", role="DEVELOPER"
    )

    _, project_id, start, _ = _create_client_and_project(
        client, admin_headers, name="Schedule Audit"
    )
    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": dev_a_id,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 50,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    task_res = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Calendar Task",
            "employee_ids": [dev_a_id],
            "start_date": start.isoformat(),
            "deadline": (start + timedelta(days=4)).isoformat(),
            "estimated_hours": "8.00",
        },
        headers=admin_headers,
    )
    assert task_res.status_code == 201

    meeting_day = (start + timedelta(days=1)).isoformat()
    meet_res = client.post(
        "/meetings",
        json={
            "title": "Calendar Standup",
            "starts_at": f"{meeting_day}T10:00:00+00:00",
            "ends_at": f"{meeting_day}T11:00:00+00:00",
            "employee_ids": [dev_a_id],
        },
        headers=admin_headers,
    )
    assert meet_res.status_code == 201

    params = {
        "from": f"{start.isoformat()}T00:00:00+00:00",
        "to": f"{(start + timedelta(days=3)).isoformat()}T00:00:00+00:00",
    }

    # Pracownik widzi swoj grafik (zarowno TASK, jak i MEETING)
    own = client.get(
        f"/employees/{dev_a_id}/schedule", params=params, headers=dev_a_headers
    )
    assert own.status_code == 200
    types = {item["entry_type"] for item in own.json()}
    assert types == {"TASK", "MEETING"}

    # Inny pracownik dostaje 403
    other = client.get(
        f"/employees/{dev_a_id}/schedule", params=params, headers=dev_b_headers
    )
    assert other.status_code == 403

    # Admin widzi grafik pracownika
    as_admin = client.get(
        f"/employees/{dev_a_id}/schedule", params=params, headers=admin_headers
    )
    assert as_admin.status_code == 200

    # Bledny zakres dat -> 422
    bad_range = client.get(
        f"/employees/{dev_a_id}/schedule",
        params={"from": params["to"], "to": params["from"]},
        headers=dev_a_headers,
    )
    assert bad_range.status_code == 422


def test_subtasks_constraints_and_parent_completion_block(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_id, _ = _register_and_login(
        client, admin_headers, email="audit-sub-dev@tasktime.com", role="DEVELOPER"
    )
    _, project_id, start, _ = _create_client_and_project(
        client, admin_headers, name="Subtask Constraints"
    )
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

    p_start = start + timedelta(days=2)
    p_end = start + timedelta(days=10)
    parent = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Parent Task",
            "employee_ids": [dev_id],
            "status": "IN_PROGRESS",
            "start_date": p_start.isoformat(),
            "deadline": p_end.isoformat(),
            "estimated_hours": "10.00",
        },
        headers=admin_headers,
    )
    assert parent.status_code == 201
    parent_id = parent.json()["task_id"]

    # Podzadanie przed data startu rodzica -> 422
    bad_dates = client.post(
        f"/tasks/{parent_id}/subtasks",
        json={
            "title": "Too early subtask",
            "start_date": (p_start - timedelta(days=1)).isoformat(),
            "deadline": p_end.isoformat(),
            "estimated_hours": "2.00",
        },
        headers=admin_headers,
    )
    assert bad_dates.status_code == 422

    # Podzadanie 1 (6h) -> OK
    sub1 = client.post(
        f"/tasks/{parent_id}/subtasks",
        json={
            "title": "Subtask 1",
            "start_date": p_start.isoformat(),
            "deadline": (p_start + timedelta(days=3)).isoformat(),
            "estimated_hours": "6.00",
        },
        headers=admin_headers,
    )
    assert sub1.status_code == 201
    sub1_id = sub1.json()["task_id"]

    # Podzadanie 2 (5h -> suma 11h > 10h rodzica) -> 422
    over_est = client.post(
        f"/tasks/{parent_id}/subtasks",
        json={
            "title": "Subtask over estimate",
            "start_date": p_start.isoformat(),
            "deadline": p_end.isoformat(),
            "estimated_hours": "5.00",
        },
        headers=admin_headers,
    )
    assert over_est.status_code == 422

    # Nie mozna usunac rodzica, dopoki ma podzadania -> 409
    assert client.delete(f"/tasks/{parent_id}", headers=admin_headers).status_code == 409

    # Nie mozna zatwierdzic rodzica jako DONE, dopoki podzadanie nie jest DONE -> 409
    assert (
        client.patch(
            f"/tasks/{parent_id}", json={"status": "REVIEW"}, headers=admin_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/tasks/{parent_id}/review/approve", headers=admin_headers
        ).status_code
        == 409
    )

    # Po zakonczeniu podzadania mozna zatwierdzic rodzica
    for st in ("TODO", "IN_PROGRESS", "REVIEW", "DONE"):
        assert (
            client.patch(
                f"/tasks/{sub1_id}", json={"status": st}, headers=admin_headers
            ).status_code
            == 200
        )
    approved = client.post(f"/tasks/{parent_id}/review/approve", headers=admin_headers)
    assert approved.status_code == 200
    assert approved.json()["status"] == "DONE"


def test_reports_workload_and_pm_isolation(
    client: TestClient, admin_headers: dict[str, str]
):
    pm1_id, pm1_headers = _register_and_login(
        client, admin_headers, email="audit-pm1@tasktime.com", role="PM"
    )
    _, pm2_headers = _register_and_login(
        client, admin_headers, email="audit-pm2@tasktime.com", role="PM"
    )
    dev_id, dev_headers = _register_and_login(
        client,
        admin_headers,
        email="audit-rep-dev@tasktime.com",
        role="DEVELOPER",
        hourly_rate="100.00",
    )

    _, project_id, start, deadline = _create_client_and_project(
        client, admin_headers, name="PM Report Isolation", manager_id=pm1_id
    )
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

    parent_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Root Report Task",
            "status": "IN_PROGRESS",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "10.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    sub_id = client.post(
        f"/tasks/{parent_id}/subtasks",
        json={
            "title": "Child Report Task",
            "employee_ids": [dev_id],
            "status": "IN_PROGRESS",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "4.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    # Logowanie czasu na podzadaniu powinno zsumowac sie do zadania glownego
    assert (
        client.post(
            "/me/time-logs",
            json={
                "task_id": sub_id,
                "work_date": start.isoformat(),
                "hours_spent": "2.50",
                "work_description": "Subtask work",
            },
            headers=dev_headers,
        ).status_code
        == 201
    )

    # PM1 widzi raport swojego projektu
    pm1_rep = client.get(f"/reports/projects/{project_id}", headers=pm1_headers)
    assert pm1_rep.status_code == 200
    assert Decimal(pm1_rep.json()["actual_hours"]) == Decimal("2.50")
    assert Decimal(pm1_rep.json()["labor_cost"]) == Decimal("250.00")

    # PM2 nie moze podejrzec cudzego projektu -> 404
    assert (
        client.get(f"/reports/projects/{project_id}", headers=pm2_headers).status_code
        == 404
    )

    # /reports/workload dla PM bez project_id -> 422, z project_id -> 200
    today_str = start.isoformat()
    assert (
        client.get(
            f"/reports/workload?from={today_str}&to={today_str}", headers=pm1_headers
        ).status_code
        == 422
    )
    wl = client.get(
        f"/reports/workload?from={today_str}&to={today_str}&project_id={project_id}",
        headers=pm1_headers,
    )
    assert wl.status_code == 200
    dev_row = next(r for r in wl.json() if r["employee_id"] == dev_id)
    assert dev_row["current_allocation_percentage"] == 50
    assert Decimal(dev_row["actual_hours"]) == Decimal("2.50")

    # /reports/me dla pracownika
    my_rep = client.get(
        f"/reports/me?from={today_str}&to={today_str}", headers=dev_headers
    )
    assert my_rep.status_code == 200
    assert Decimal(my_rep.json()["actual_hours"]) == Decimal("2.50")
    assert Decimal(my_rep.json()["labor_cost"]) == Decimal("250.00")


def test_time_logs_update_delete_permissions(
    client: TestClient, admin_headers: dict[str, str]
):
    dev1_id, dev1_headers = _register_and_login(
        client, admin_headers, email="audit-tl-dev1@tasktime.com", role="DEVELOPER"
    )
    _, dev2_headers = _register_and_login(
        client, admin_headers, email="audit-tl-dev2@tasktime.com", role="DEVELOPER"
    )

    _, project_id, start, deadline = _create_client_and_project(
        client, admin_headers, name="TimeLog Perms"
    )
    assert (
        client.post(
            f"/projects/{project_id}/members",
            json={
                "employee_id": dev1_id,
                "project_role": "BACKEND_DEV",
                "allocation_percentage": 50,
            },
            headers=admin_headers,
        ).status_code
        == 201
    )

    task_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Loggable Task",
            "employee_ids": [dev1_id],
            "status": "IN_PROGRESS",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "8.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    log_id = client.post(
        "/me/time-logs",
        json={
            "task_id": task_id,
            "work_date": start.isoformat(),
            "hours_spent": "2.00",
            "work_description": "Initial work",
        },
        headers=dev1_headers,
    ).json()["time_log_id"]

    # Inny pracownik nie moze edytowac ani usunac cudzego wpisu -> 403
    assert (
        client.patch(
            f"/time-logs/{log_id}",
            json={"hours_spent": "5.00"},
            headers=dev2_headers,
        ).status_code
        == 403
    )
    assert (
        client.delete(f"/time-logs/{log_id}", headers=dev2_headers).status_code == 403
    )

    # Wlasciciel moze edytowac swoj wpis
    upd = client.patch(
        f"/time-logs/{log_id}",
        json={"hours_spent": "3.00"},
        headers=dev1_headers,
    )
    assert upd.status_code == 200
    assert Decimal(upd.json()["hours_spent"]) == Decimal("3.00")

    # Admin moze usunac wpis pracownika
    assert (
        client.delete(f"/time-logs/{log_id}", headers=admin_headers).status_code == 204
    )


# --- Wykryte bugi w v3 (oznaczone jako xfail, zeby nie blokowac CI) ---


@pytest.mark.xfail(
    reason="BUG: DEVELOPER moze utworzyc podzadanie od razu ze statusem DONE, omijajac review"
)
def test_bug_developer_cannot_create_subtask_directly_as_done(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_id, dev_headers = _register_and_login(
        client, admin_headers, email="bug-dev-done@tasktime.com", role="DEVELOPER"
    )
    _, project_id, start, deadline = _create_client_and_project(
        client, admin_headers, name="Bug Dev Done"
    )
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
    parent_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Parent for bypass",
            "status": "IN_PROGRESS",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "10.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    res = client.post(
        f"/tasks/{parent_id}/subtasks",
        json={
            "title": "Bypassed DONE subtask",
            "status": "DONE",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "2.00",
        },
        headers=dev_headers,
    )
    assert res.status_code in (403, 422)


@pytest.mark.xfail(
    reason="BUG: ANALYST moze utworzyc zadanie od razu ze statusem DONE mimo blokady w PATCH"
)
def test_bug_analyst_cannot_create_task_directly_as_done(
    client: TestClient, admin_headers: dict[str, str]
):
    _, analyst_headers = _register_and_login(
        client, admin_headers, email="bug-analyst-done@tasktime.com", role="ANALYST"
    )
    _, project_id, start, deadline = _create_client_and_project(
        client, admin_headers, name="Bug Analyst Done"
    )

    res = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Analyst DONE bypass",
            "status": "DONE",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "4.00",
        },
        headers=analyst_headers,
    )
    assert res.status_code in (403, 422)


@pytest.mark.xfail(
    reason="BUG: PATCH /meetings/{id} waliduje aktywnosc usuwanych uczestnikow (422 po dezaktywacji)"
)
def test_bug_meeting_can_remove_deactivated_participant(
    client: TestClient, admin_headers: dict[str, str]
):
    emp_id, _ = _register_and_login(
        client, admin_headers, email="bug-deact-meet@tasktime.com", role="DEVELOPER"
    )
    meet = client.post(
        "/meetings",
        json={
            "title": "Meeting before deactivation",
            "starts_at": "2027-04-10T09:00:00+00:00",
            "ends_at": "2027-04-10T10:00:00+00:00",
            "employee_ids": [emp_id],
        },
        headers=admin_headers,
    )
    assert meet.status_code == 201
    meeting_id = meet.json()["meeting_id"]

    assert (
        client.patch(
            f"/employees/{emp_id}/status",
            json={"is_active": False},
            headers=admin_headers,
        ).status_code
        == 200
    )

    # Proba usuniecia nieaktywnego uczestnika ze spotkania powinna sie udac (200)
    updated = client.patch(
        f"/meetings/{meeting_id}",
        json={"employee_ids": []},
        headers=admin_headers,
    )
    assert updated.status_code == 200
    assert updated.json()["employee_ids"] == []


@pytest.mark.xfail(
    reason="BUG: pracownik moze edytowac time-log na zadaniu juz zamknietym jako DONE"
)
def test_bug_cannot_edit_time_log_on_completed_task(
    client: TestClient, admin_headers: dict[str, str]
):
    dev_id, dev_headers = _register_and_login(
        client, admin_headers, email="bug-tl-done@tasktime.com", role="DEVELOPER"
    )
    _, project_id, start, deadline = _create_client_and_project(
        client, admin_headers, name="Bug TimeLog Done"
    )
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
    task_id = client.post(
        f"/projects/{project_id}/tasks",
        json={
            "title": "Done TimeLog Task",
            "employee_ids": [dev_id],
            "status": "IN_PROGRESS",
            "start_date": start.isoformat(),
            "deadline": deadline.isoformat(),
            "estimated_hours": "8.00",
        },
        headers=admin_headers,
    ).json()["task_id"]

    log_id = client.post(
        "/me/time-logs",
        json={
            "task_id": task_id,
            "work_date": start.isoformat(),
            "hours_spent": "1.00",
            "work_description": "Before done",
        },
        headers=dev_headers,
    ).json()["time_log_id"]

    assert (
        client.patch(
            f"/tasks/{task_id}", json={"status": "REVIEW"}, headers=admin_headers
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/tasks/{task_id}/review/approve", headers=admin_headers
        ).status_code
        == 200
    )

    # Po zamknieciu zadania edycja godzin powinna zostac zablokowana (409)
    edit = client.patch(
        f"/time-logs/{log_id}",
        json={"hours_spent": "24.00"},
        headers=dev_headers,
    )
    assert edit.status_code == 409