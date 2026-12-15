from __future__ import annotations

from datetime import date, timedelta

import streamlit as st

from components.auth_guard import require_login
from components.ui import (
    PROJECT_STATUS_LABELS,
    TASK_STATUS_LABELS,
    label,
    page_header,
    stop_on_api_error,
    todo_backend,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

OPEN_TASK_STATUSES = ("BACKLOG", "TODO")

user = require_login()
today = date.today()
page_header(f"Dzień dobry, {user.display_name}", f"Podsumowanie na {today:%d.%m.%Y}")

if user.role not in (ROLE_ADMIN, ROLE_PM):
    todo_backend(
        "Backend nie udostępnia jeszcze danych dla ról DEVELOPER, ANALYST i TESTER. "
        "Twoje zadania i czas pracy pojawią się tutaj po dodaniu odpowiednich endpointów."
    )
    st.stop()

try:
    projects = [p for p in reference.projects() if p["status"] != "COMPLETED"]
    clients = {c["client_id"]: c for c in reference.clients()}
    tasks_by_project = {
        p["project_id"]: api_client.get_all(f"/projects/{p['project_id']}/tasks") for p in projects
    }
except ApiError as error:
    stop_on_api_error(error)

project_names = {p["project_id"]: p["name"] for p in projects}
all_tasks = [task for tasks in tasks_by_project.values() for task in tasks]
my_tasks = [t for t in all_tasks if user.employee_id in t["employee_ids"] and t["status"] != "DONE"]
free_tasks = [t for t in all_tasks if not t["employee_ids"] and t["status"] in OPEN_TASK_STATUSES]
deadline_soon = [
    p for p in projects if date.fromisoformat(p["deadline"]) <= today + timedelta(days=30)
]

c1, c2, c3 = st.columns(3)
c1.metric("Otwarte projekty", len(projects))
c2.metric("Terminy w ciągu 30 dni", len(deadline_soon))
c3.metric("Aktywni klienci", sum(c["status"] == "ACTIVE" for c in clients.values()))

c4, c5, _ = st.columns(3)
c4.metric("Moje otwarte zadania", len(my_tasks))
c5.metric("Wolne zadania bez wykonawcy", len(free_tasks))

st.subheader("Otwarte projekty")
if projects:
    rows = []
    for p in sorted(projects, key=lambda p: p["deadline"]):
        tasks = tasks_by_project[p["project_id"]]
        client = clients.get(p["client_id"])
        rows.append(
            {
                "Projekt": p["name"],
                "Klient": client["company_name"] if client else "–",
                "Status": label(PROJECT_STATUS_LABELS, p["status"]),
                "Termin": p["deadline"],
                "Dni do terminu": (date.fromisoformat(p["deadline"]) - today).days,
                "Zadania zrobione": f"{sum(t['status'] == 'DONE' for t in tasks)} / {len(tasks)}",
                "Estymacja projektu (h)": float(p["estimated_hours"] or 0),
                "Suma estymacji zadań (h)": sum(float(t["estimated_hours"]) for t in tasks),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    todo_backend(
        "Porównanie czasu zaraportowanego z estymacją pojawi się po dodaniu "
        "endpointów ewidencji czasu pracy (time_logs)."
    )
else:
    st.info("Brak otwartych projektów.")

st.subheader("Moje zadania")
if my_tasks:
    st.dataframe(
        [
            {
                "Zadanie": f"#{t['task_id']} {t['title']}",
                "Projekt": project_names[t["project_id"]],
                "Status": label(TASK_STATUS_LABELS, t["status"]),
                "Termin": t["deadline"],
                "Estymacja (h)": float(t["estimated_hours"]),
            }
            for t in sorted(my_tasks, key=lambda t: t["deadline"])
        ],
        hide_index=True,
        width="stretch",
    )
else:
    st.caption("Nie masz otwartych zadań.")
