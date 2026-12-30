from datetime import date
import streamlit as st
from components.auth_guard import require_login
from components.ui import (
    DATE_FORMAT,
    clickable_table,
    confirm_delete,
    number_or_zero,
    page_header,
    save,
    save_changes,
    show_flash,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

# Statusy zadań, do których backend pozwala wpisać godziny
LOG_STATUSES = ["TODO", "IN_PROGRESS", "REVIEW"]
MY_LOGS = "Moje wpisy"
TEAM_LOGS = "Wpisy zespołu"

user = require_login()
is_manager = user.role == ROLE_ADMIN or user.role == ROLE_PM
today = date.today()
page_header("Ewidencja czasu", "Godziny przepracowane nad zadaniami")
show_flash()

show_team = False
if is_manager:
    view = st.radio("Widok", [TEAM_LOGS, MY_LOGS], horizontal=True, key="logs_view")
    show_team = view == TEAM_LOGS

def titles_with_id(tasks):
    titles = {}
    for task in tasks:
        titles[task["task_id"]] = f"#{task['task_id']} {task['title']}"
    return titles

def log_fields(log):
    log_date = date.fromisoformat(log["work_date"])
    last_date = today
    if log_date > today:
        last_date = log_date
    column_date, column_hours = st.columns(2)
    work_date = column_date.date_input(
        "Data pracy", log_date, max_value=last_date, format=DATE_FORMAT
    )
    hours = column_hours.number_input(
        "Godziny", min_value=0.01, max_value=24.0, step=0.5, value=log["hours_spent"]
    )
    description = st.text_area("Opis pracy", log["work_description"])
    return {
        "work_date": work_date.isoformat(),
        "hours_spent": round(hours, 2),
        "work_description": description,
    }

# Pobranie zadań i wpisów: wpisy zespołu do wybranego zadania albo własne
try:
    if show_team:
        projects = reference.projects()
        if len(projects) == 0:
            st.caption("Brak projektów.")
            st.stop()
        project_names = reference.names_by_id(projects, "project_id", "name")
        project_id = st.selectbox("Projekt", list(project_names), format_func=project_names.get)

        tasks = api_client.get_all(f"/projects/{project_id}/tasks")
        if len(tasks) == 0:
            st.caption("Brak zadań w tym projekcie.")
            st.stop()
        task_titles = titles_with_id(tasks)
        task_id = st.selectbox(
            "Zadanie", list(task_titles), format_func=task_titles.get, key=f"task_{project_id}"
        )
        logs = api_client.get_all(f"/tasks/{task_id}/time-logs")
        employee_names = reference.employee_names(reference.active_employees())
    else:
        my_tasks = api_client.get_all("/me/tasks")
        task_titles = titles_with_id(my_tasks)
        logs = api_client.get_all("/me/time-logs")
        employee_names = {user.employee_id: user.display_name}
except ApiError as error:
    stop_on_api_error(error)

# Dodawanie własnego wpisu
if not show_team:
    open_tasks = []
    for task in my_tasks:
        if task["status"] in LOG_STATUSES:
            open_tasks.append(task)
    open_titles = titles_with_id(open_tasks)

    with st.expander("Dodaj wpis"):
        if len(open_titles) == 0:
            st.caption("Nie masz zadań, do których można wpisać godziny.")
        else:
            empty_log = {"work_date": today.isoformat(), "hours_spent": 1.0, "work_description": ""}
            with st.form("add_log", clear_on_submit=True):
                task_id = st.selectbox("Zadanie", list(open_titles), format_func=open_titles.get)
                new_log = log_fields(empty_log)
                new_log["task_id"] = task_id
                if st.form_submit_button("Dodaj", type="primary"):
                    save("POST", "/me/time-logs", new_log, "Dodano wpis czasu pracy.")

# Lista wpisów
rows = []
log_ids = []
total_hours = 0.0
for log in logs:
    hours = number_or_zero(log["hours_spent"])
    total_hours = total_hours + hours
    task_title = task_titles.get(log["task_id"], f"Zadanie #{log['task_id']}")
    employee_id = log["employee_id"]
    employee_name = employee_names.get(employee_id, f"Pracownik #{employee_id}")
    rows.append(
        {
            "Data": date.fromisoformat(log["work_date"]),
            "Pracownik": employee_name,
            "Zadanie": task_title,
            "Godziny": hours,
            "Opis pracy": log["work_description"],
        }
    )
    log_ids.append(log["time_log_id"])

st.subheader("Wpisy czasu pracy")
if len(logs) == 0:
    st.caption("Brak wpisów.")
    st.stop()
st.caption("Kliknij wpis w tabeli, aby go poprawić lub usunąć.")
log_id = clickable_table(rows, log_ids, "time_logs")
st.caption(f"Razem: {total_hours:g} h")

# Poprawianie i usuwanie klikniętego wpisu
log = reference.find_by_id(logs, "time_log_id", log_id)
if log is None:
    st.stop()
original = log.copy()
original["hours_spent"] = number_or_zero(log["hours_spent"])
log_date = date.fromisoformat(log["work_date"])
log_text = f"wpis z {log_date:%d.%m.%Y} ({original['hours_spent']:g} h)"
st.subheader(f"Wybrany {log_text}")

with st.form(f"edit_log_{log_id}"):
    edited = log_fields(original)
    if st.form_submit_button("Zapisz", type="primary"):
        save_changes(f"/time-logs/{log_id}", original, edited, "Zapisano zmiany wpisu.")

if st.button("Usuń wpis", key=f"remove_log_{log_id}"):
    confirm_delete(
        f"Czy na pewno chcesz usunąć {log_text}?",
        f"/time-logs/{log_id}",
        "Usunięto wpis czasu pracy.",
    )
