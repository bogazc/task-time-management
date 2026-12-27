from datetime import date, timedelta
import streamlit as st
from components.auth_guard import require_login
from components.ui import (
    DATE_COLUMNS,
    PROJECT_STATUS_LABELS,
    TASK_STATUS_LABELS,
    label,
    number_or_zero,
    page_header,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

OPEN_TASK_STATUSES = ["BACKLOG", "TODO"]  # zadania, których nikt jeszcze nie zaczął

def deadline_of(item):
    """Termin projektu lub zadania – używany do sortowania po terminie."""
    return item["deadline"]

def show_worker_dashboard():
    month_start = today.replace(day=1)
    try:
        my_tasks = api_client.get_all("/me/tasks")
        free_tasks = api_client.get_all("/me/tasks/available")
        report = api_client.get(f"/reports/me?from={month_start}&to={today}")
    except ApiError as error:
        stop_on_api_error(error)

    open_tasks = []
    for task in my_tasks:
        if task["status"] != "DONE":
            open_tasks.append(task)

    column1, column2, column3, column4 = st.columns(4)
    column1.metric("Moje otwarte zadania", len(open_tasks))
    column2.metric("Wolne zadania", len(free_tasks))
    column3.metric("Godziny w tym miesiącu", f"{number_or_zero(report['actual_hours']):g}")
    column4.metric("Alokacja (%)", report["current_allocation_percentage"])

    st.subheader("Moje otwarte zadania")
    if len(open_tasks) == 0:
        st.caption("Nie masz otwartych zadań.")
        return
    rows = []
    for task in sorted(open_tasks, key=deadline_of):
        rows.append(
            {
                "Zadanie": f"#{task['task_id']} {task['title']}",
                "Projekt": f"Projekt #{task['project_id']}",
                "Status": label(TASK_STATUS_LABELS, task["status"]),
                "Termin": date.fromisoformat(task["deadline"]),
                "Estymacja (h)": number_or_zero(task["estimated_hours"]),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch", column_config=DATE_COLUMNS)

user = require_login()
today = date.today()
page_header(f"Dzień dobry, {user.display_name}", f"Podsumowanie na {today:%d.%m.%Y}")

if user.role != ROLE_ADMIN and user.role != ROLE_PM:
    show_worker_dashboard()
    st.stop()

# Pobranie danych z API
try:
    clients = reference.clients()
    projects = []  
    tasks_by_project = {}  
    worked_hours = {}
    for project in reference.projects():
        if project["status"] == "COMPLETED":
            continue
        projects.append(project)
        project_id = project["project_id"]
        tasks_by_project[project_id] = api_client.get_all(f"/projects/{project_id}/tasks")
        if user.is_admin or project["manager_id"] == user.employee_id:
            report = api_client.get(f"/reports/projects/{project_id}")
            worked_hours[project_id] = number_or_zero(report["actual_hours"])
except ApiError as error:
    stop_on_api_error(error)

client_names = reference.names_by_id(clients, "client_id", "company_name")
project_names = reference.names_by_id(projects, "project_id", "name")

active_clients = 0
for client in clients:
    if client["status"] == "ACTIVE":
        active_clients = active_clients + 1

deadline_limit = today + timedelta(days=30)
deadline_soon = 0
my_tasks = []
free_tasks = 0
review_tasks = 0
for project in projects:
    if date.fromisoformat(project["deadline"]) <= deadline_limit:
        deadline_soon = deadline_soon + 1
    for task in tasks_by_project[project["project_id"]]:
        if user.employee_id in task["employee_ids"] and task["status"] != "DONE":
            my_tasks.append(task)
        if len(task["employee_ids"]) == 0 and task["status"] in OPEN_TASK_STATUSES:
            free_tasks = free_tasks + 1
        if task["status"] == "REVIEW":
            review_tasks = review_tasks + 1

column1, column2, column3 = st.columns(3)
column1.metric("Otwarte projekty", len(projects))
column2.metric("Terminy w ciągu 30 dni", deadline_soon)
column3.metric("Aktywni klienci", active_clients)

column4, column5, column6 = st.columns(3)
column4.metric("Moje otwarte zadania", len(my_tasks))
column5.metric("Wolne zadania bez wykonawcy", free_tasks)
column6.metric("Zadania do zatwierdzenia", review_tasks)

# Tabela otwartych projektów
st.subheader("Otwarte projekty")
if len(projects) == 0:
    st.info("Brak otwartych projektów.")
else:
    rows = []
    for project in sorted(projects, key=deadline_of):
        tasks = tasks_by_project[project["project_id"]]
        main_tasks = 0
        done_tasks = 0
        task_hours = 0.0
        for task in tasks:
            if task["parent_task_id"] is not None:
                continue
            main_tasks = main_tasks + 1
            if task["status"] == "DONE":
                done_tasks = done_tasks + 1
            task_hours = task_hours + number_or_zero(task["estimated_hours"])

        days_left = (date.fromisoformat(project["deadline"]) - today).days
        rows.append(
            {
                "Projekt": project["name"],
                "Klient": client_names.get(project["client_id"], "–"),
                "Status": label(PROJECT_STATUS_LABELS, project["status"]),
                "Termin": date.fromisoformat(project["deadline"]),
                "Dni do terminu": days_left,
                "Zadania zrobione": f"{done_tasks} / {main_tasks}",
                "Estymacja projektu (h)": number_or_zero(project["estimated_hours"]),
                "Suma estymacji zadań (h)": task_hours,
                "Przepracowane (h)": worked_hours.get(project["project_id"]),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch", column_config=DATE_COLUMNS)
    st.caption("Przepracowane godziny widzi ADMIN i kierownik danego projektu.")

# Tabela moich zadań
st.subheader("Moje zadania")
if len(my_tasks) == 0:
    st.caption("Nie masz otwartych zadań.")
else:
    rows = []
    for task in sorted(my_tasks, key=deadline_of):
        rows.append(
            {
                "Zadanie": f"#{task['task_id']} {task['title']}",
                "Projekt": project_names[task["project_id"]],
                "Status": label(TASK_STATUS_LABELS, task["status"]),
                "Termin": date.fromisoformat(task["deadline"]),
                "Estymacja (h)": number_or_zero(task["estimated_hours"]),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch", column_config=DATE_COLUMNS)
