from __future__ import annotations

from typing import Any

from services import api_client
from services.api_client import ApiError


def clients() -> list[dict[str, Any]]:
    return api_client.get_all("/clients")


def projects(params: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    return api_client.get_all("/projects", params)


def active_employees() -> list[dict[str, Any]]:
    """Aktywni pracownicy (id, imię, nazwisko); dostępne dla ADMIN i PM."""
    return api_client.get_all("/client-interactions/participants")


def technologies() -> list[dict[str, Any]] | None:
    """Katalog technologii albo ``None``, gdy rola nie ma do niego dostępu (403)."""
    try:
        return api_client.get("/technologies")
    except ApiError as error:
        if error.is_forbidden:
            return None
        raise


def project_members(project_id: int) -> list[dict[str, Any]]:
    return api_client.get(f"/projects/{project_id}/members")


def allocation_by_employee(project_list: list[dict[str, Any]]) -> dict[int, int]:
    """Suma procentowej alokacji pracowników w projektach, które nie są zakończone."""
    totals: dict[int, int] = {}
    for project in project_list:
        if project["status"] == "COMPLETED":
            continue
        for member in project_members(project["project_id"]):
            employee_id = member["employee_id"]
            totals[employee_id] = totals.get(employee_id, 0) + member["allocation_percentage"]
    return totals


def person_name(person: dict[str, Any]) -> str:
    return f"{person['first_name']} {person['last_name']}"