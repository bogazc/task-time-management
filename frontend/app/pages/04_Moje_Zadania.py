from datetime import date
import streamlit as st
from components.auth_guard import require_login
from components.ui import (
    TASK_STATUS_LABELS,
    clickable_table,
    filter_selectbox,
    flash_success,
    label,
    number_or_zero,
    page_header,
    save,
    show_api_error,
    show_flash,
    stop_on_api_error,
    todo_backend,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

# Następny krok: nazwa przycisku i status, który ustawia
NEXT_STEPS = {
    "BACKLOG": {"button": "Przyjmij", "status": "TODO"},
    "TODO": {"button": "Rozpocznij", "status": "IN_PROGRESS"},
    "IN_PROGRESS": {"button": "Oddaj do sprawdzenia", "status": "REVIEW"},
    "REVIEW": {"button": "Zatwierdź", "status": "DONE"},
}

user = require_login()
is_manager = user.role == ROLE_ADMIN or user.role == ROLE_PM
page_header("Moje zadania", "Zadania przypisane do mnie")
show_flash()

my_tasks = []
free_tasks = []
my_logs = []
project_names = {}
try:
    if is_manager:
        project_names = reference.names_by_id(reference.projects(), "project_id", "name")
        for project_id in project_names:
            for task in api_client.get_all(f"/projects/{project_id}/tasks"):
                if user.employee_id in task["employee_ids"]:
                    my_tasks.append(task)
    else:
        my_tasks = api_client.get_all("/me/tasks")
        free_tasks = api_client.get_all("/me/tasks/available")
        my_logs = api_client.get_all("/me/time-logs")
except ApiError as error:
    stop_on_api_error(error)

def task_row(task):
    if task["parent_task_id"] is None:
        parent = "–"
    else:
        parent = f"#{task['parent_task_id']}"
    return {
        "ID": task["task_id"],
        "Zadanie": task["title"],
        "Zadanie główne": parent,
        "Projekt": project_names.get(task["project_id"], f"Projekt #{task['project_id']}"),
        "Status": label(TASK_STATUS_LABELS, task["status"]),
        "Start": date.fromisoformat(task["start_date"]),
        "Termin": date.fromisoformat(task["deadline"]),
        "Estymacja (h)": number_or_zero(task["estimated_hours"]),
    }

def show_description(task):
    if task["description"] is None:
        st.caption("Brak opisu.")
    else:
        st.text(task["description"])

def change_status(task, message):
    new_status = NEXT_STEPS[task["status"]]["status"]
    if is_manager:
        path = f"/tasks/{task['task_id']}"
    else:
        path = f"/me/tasks/{task['task_id']}/status"
    save("PATCH", path, {"status": new_status}, message)

def show_hours(task):
    estimated = number_or_zero(task["estimated_hours"])
    if is_manager:
        st.write(f"Estymacja: **{estimated:g} h**")
        todo_backend("Moje godziny")
        return
    my_hours = 0.0
    for log in my_logs:
        if log["task_id"] == task["task_id"]:
            my_hours = my_hours + number_or_zero(log["hours_spent"])
    st.write(f"Estymacja: **{estimated:g} h**, moje godziny: **{my_hours:g} h**")
    if task["status"] == "IN_PROGRESS":
        st.caption("Godziny dodasz na stronie Ewidencja czasu.")

def claim_task(task):
    """Pobiera zadanie; zadanie z backlogu przechodzi od razu do „Do zrobienia”."""
    path = f"/me/tasks/{task['task_id']}"
    try:
        api_client.request("POST", path + "/claim")
        if task["status"] == "BACKLOG":
            api_client.request("PATCH", path + "/status", json={"status": "TODO"})
    except ApiError as error:
        show_api_error(error)
        return
    flash_success(f"Pobrano zadanie {task['title']}. Jest teraz w zakładce Moje zadania.")
    st.rerun()

if is_manager:
    tab_my = st.container()
else:
    tab_my, tab_free = st.tabs(
        ["Moje zadania", "Wolne zadania"], key="my_task_tabs", on_change="rerun"
    )

# Zakładka: Moje zadania
with tab_my:
    filter_status = filter_selectbox(
        st, "Status", TASK_STATUS_LABELS, "Wszystkie", key="filter_my_status"
    )
    rows = []
    shown_ids = []
    task_id = None
    for task in my_tasks:
        if filter_status is not None and task["status"] != filter_status:
            continue
        rows.append(task_row(task))
        shown_ids.append(task["task_id"])
    if len(rows) == 0:
        st.caption("Brak zadań.")
    else:
        st.caption("Kliknij zadanie w tabeli, aby zobaczyć opis i zmienić status.")
        task_id = clickable_table(rows, shown_ids, "my_tasks")

    task = reference.find_by_id(my_tasks, "task_id", task_id)
    if task is not None:
        st.subheader(f"#{task_id} {task['title']}")
        show_description(task)
        status_name = TASK_STATUS_LABELS[task["status"]]
        st.write(f"Obecny status: **{status_name}**")
        show_hours(task)
        # ID i status w kluczu: kliknięcie nie trafi w inne zadanie po odświeżeniu listy.
        step_key = f"step_{task_id}_{task['status']}"
        if task["status"] == "DONE":
            st.caption("Zadanie jest zakończone.")
        elif task["status"] == "REVIEW" and not is_manager:
            st.caption("Zadanie czeka na zatwierdzenie przez kierownika projektu.")
        else:
            step = NEXT_STEPS[task["status"]]
            if st.button(step["button"], type="primary", key=step_key):
                next_name = TASK_STATUS_LABELS[step["status"]]
                change_status(task, f"Zadanie {task['title']} ma teraz status: {next_name}.")

if is_manager:
    st.stop()

# Zakładka: Wolne zadania
with tab_free:
    if len(free_tasks) == 0:
        st.caption("Brak wolnych zadań w Twoich projektach.")
    else:
        rows = []
        free_ids = []
        for task in free_tasks:
            rows.append(task_row(task))
            free_ids.append(task["task_id"])
        st.caption("Kliknij zadanie w tabeli, aby zobaczyć opis i je pobrać.")
        task_id = clickable_table(rows, free_ids, "free_tasks")

        task = reference.find_by_id(free_tasks, "task_id", task_id)
        if task is not None:
            st.subheader(f"#{task_id} {task['title']}")
            show_description(task)
            if st.button("Pobierz zadanie", type="primary", key=f"claim_{task_id}"):
                claim_task(task)
