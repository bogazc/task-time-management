from __future__ import annotations

import threading
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Any

import streamlit as st

TASK_STATUSES = ["BACKLOG", "TODO", "IN_PROGRESS", "REVIEW", "DONE"]
OPEN_STATUSES = {"BACKLOG", "TODO"}


class BacklogError(Exception):
    pass


@dataclass
class _Store:
    lock: threading.Lock = field(default_factory=threading.Lock)
    tasks: dict[int, dict[str, Any]] = field(default_factory=dict)
    time_logs: dict[int, dict[str, Any]] = field(default_factory=dict)
    next_task_id: int = 1
    next_log_id: int = 1


@st.cache_resource
def _store() -> _Store:
    return _Store()


def _copy(item: dict[str, Any]) -> dict[str, Any]:
    return dict(item)


# --- Zadania ----------------------------------------------------------------------------


def list_tasks(
    *,
    project_id: int | None = None,
    assignee_id: int | None = None,
    unassigned: bool = False,
) -> list[dict[str, Any]]:
    store = _store()
    with store.lock:
        tasks = [_copy(t) for t in store.tasks.values()]
    if project_id is not None:
        tasks = [t for t in tasks if t["project_id"] == project_id]
    if assignee_id is not None:
        tasks = [t for t in tasks if t["assignee_id"] == assignee_id]
    if unassigned:
        tasks = [t for t in tasks if t["assignee_id"] is None and t["status"] in OPEN_STATUSES]
    return sorted(tasks, key=lambda t: t["task_id"])


def get_task(task_id: int) -> dict[str, Any] | None:
    store = _store()
    with store.lock:
        task = store.tasks.get(task_id)
        return _copy(task) if task else None


def create_task(
    *,
    project_id: int,
    project_name: str,
    title: str,
    description: str | None,
    estimated_hours: Decimal,
    required_technology: dict[str, Any] | None,
    parent_task_id: int | None,
    status: str = "BACKLOG",
) -> dict[str, Any]:
    title = title.strip()
    if not title or len(title) > 200:
        raise BacklogError("Tytuł zadania musi mieć od 1 do 200 znaków.")
    if estimated_hours < 0:
        raise BacklogError("Estymacja nie może być ujemna.")
    if status not in TASK_STATUSES:
        raise BacklogError("Nieznany status zadania.")
    store = _store()
    with store.lock:
        if parent_task_id is not None:
            parent = store.tasks.get(parent_task_id)
            if parent is None or parent["project_id"] != project_id:
                raise BacklogError("Zadanie nadrzędne musi należeć do tego samego projektu.")
        task = {
            "task_id": store.next_task_id,
            "project_id": project_id,
            "project_name": project_name,
            "parent_task_id": parent_task_id,
            "assignee_id": None,
            "assignee_name": None,
            "required_technology_id": (required_technology or {}).get("technology_id"),
            "required_technology_name": (required_technology or {}).get("name"),
            "technology_guidelines": (required_technology or {}).get("recommendation_guidelines"),
            "title": title,
            "description": (description or "").strip() or None,
            "status": status,
            "estimated_hours": estimated_hours,
        }
        store.tasks[task["task_id"]] = task
        store.next_task_id += 1
        return _copy(task)


def claim_task(task_id: int, employee_id: int, employee_name: str) -> dict[str, Any]:
    """Atomowe pobranie wolnego zadania (warunek: assignee_id IS NULL)."""
    store = _store()
    with store.lock:
        task = store.tasks.get(task_id)
        if task is None:
            raise BacklogError("Zadanie nie istnieje.")
        if task["assignee_id"] is not None:
            raise BacklogError("Zadanie zostało już pobrane przez inną osobę.")
        task.update(assignee_id=employee_id, assignee_name=employee_name, status="IN_PROGRESS")
        return _copy(task)


def update_task(task_id: int, **changes: Any) -> dict[str, Any]:
    store = _store()
    with store.lock:
        task = store.tasks.get(task_id)
        if task is None:
            raise BacklogError("Zadanie nie istnieje.")
        if "status" in changes and changes["status"] not in TASK_STATUSES:
            raise BacklogError("Nieznany status zadania.")
        task.update(changes)
        return _copy(task)


# --- Czas pracy -------------------------------------------------------------------------


def _validate_log(hours: Decimal, description: str) -> None:
    if not Decimal("0") < hours <= Decimal("24"):
        raise BacklogError("Liczba godzin musi być większa od 0 i nie większa niż 24.")
    if not description.strip():
        raise BacklogError("Opis wykonanej pracy jest wymagany.")


def list_time_logs(
    *, employee_id: int | None = None, project_id: int | None = None
) -> list[dict[str, Any]]:
    store = _store()
    with store.lock:
        logs = [_copy(log) for log in store.time_logs.values()]
    if employee_id is not None:
        logs = [log for log in logs if log["employee_id"] == employee_id]
    if project_id is not None:
        logs = [log for log in logs if log["project_id"] == project_id]
    return sorted(logs, key=lambda log: (log["work_date"], log["time_log_id"]), reverse=True)


def create_time_log(
    *,
    task_id: int,
    employee_id: int,
    employee_name: str,
    work_date: date,
    hours_spent: Decimal,
    work_description: str,
) -> dict[str, Any]:
    _validate_log(hours_spent, work_description)
    store = _store()
    with store.lock:
        task = store.tasks.get(task_id)
        if task is None:
            raise BacklogError("Zadanie nie istnieje.")
        log = {
            "time_log_id": store.next_log_id,
            "task_id": task_id,
            "task_title": task["title"],
            "project_id": task["project_id"],
            "project_name": task["project_name"],
            "employee_id": employee_id,
            "employee_name": employee_name,
            "work_date": work_date,
            "hours_spent": hours_spent,
            "work_description": work_description.strip(),
        }
        store.time_logs[log["time_log_id"]] = log
        store.next_log_id += 1
        return _copy(log)


def update_time_log(
    log_id: int, employee_id: int, *, work_date: date, hours_spent: Decimal, work_description: str
) -> dict[str, Any]:
    _validate_log(hours_spent, work_description)
    store = _store()
    with store.lock:
        log = store.time_logs.get(log_id)
        if log is None or log["employee_id"] != employee_id:
            raise BacklogError("Można poprawiać tylko własne wpisy.")
        log.update(
            work_date=work_date,
            hours_spent=hours_spent,
            work_description=work_description.strip(),
        )
        return _copy(log)


def delete_time_log(log_id: int, employee_id: int) -> None:
    store = _store()
    with store.lock:
        log = store.time_logs.get(log_id)
        if log is None or log["employee_id"] != employee_id:
            raise BacklogError("Można usuwać tylko własne wpisy.")
        del store.time_logs[log_id]


def hours_by_task() -> dict[int, Decimal]:
    totals: dict[int, Decimal] = {}
    for log in list_time_logs():
        totals[log["task_id"]] = totals.get(log["task_id"], Decimal("0")) + log["hours_spent"]
    return totals