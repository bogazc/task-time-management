import streamlit as st
from components.auth_guard import require_login
from components.ui import (
    TASK_STATUS_LABELS,
    filter_selectbox,
    label,
    number_or_zero,
    page_header,
    save,
    show_flash,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

TASK_STATUSES = list(TASK_STATUS_LABELS)

user = require_login()
is_manager = user.role == ROLE_ADMIN or user.role == ROLE_PM
page_header("Moje zadania", "Zadania przypisane do mnie")
show_flash()

my_tasks = []
free_tasks = []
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
        "Start": task["start_date"],
        "Termin": task["deadline"],
        "Estymacja (h)": number_or_zero(task["estimated_hours"]),
    }

def show_description(task):
    if task["description"] is None:
        st.caption("Brak opisu.")
    else:
        st.text(task["description"])

if is_manager:
    tab_my = st.container()
else:
    tab_my, tab_free = st.tabs(["Moje zadania", "Wolne zadania"])

# Zakładka: Moje zadania
with tab_my:
    filter_status = filter_selectbox(
        st, "Status", TASK_STATUS_LABELS, "Wszystkie", key="filter_my_status"
    )
    rows = []
    for task in my_tasks:
        if filter_status is not None and task["status"] != filter_status:
            continue
        rows.append(task_row(task))
    if len(rows) == 0:
        st.caption("Brak zadań.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")

    open_titles = {}
    for task in my_tasks:
        if task["status"] != "DONE":
            open_titles[task["task_id"]] = f"#{task['task_id']} {task['title']}"

    if len(open_titles) > 0:
        st.subheader("Zmiana statusu")
        task_id = st.selectbox(
            "Zadanie", list(open_titles), format_func=open_titles.get, key="my_task"
        )
        task = reference.find_by_id(my_tasks, "task_id", task_id)
        show_description(task)

        position = TASK_STATUSES.index(task["status"])
        next_status = TASK_STATUSES[position + 1]
        status_name = TASK_STATUS_LABELS[task["status"]]
        next_name = TASK_STATUS_LABELS[next_status]
        st.write(f"Obecny status: **{status_name}**")
        # ID i status w kluczu: kliknięcie nie trafi w inne zadanie po odświeżeniu listy.
        button_key = f"status_{task_id}_{next_status}"
        if st.button(f"Zmień na: {next_name}", type="primary", key=button_key):
            message = f"Zmieniono status zadania {task['title']} na: {next_name}."
            if is_manager:
                path = f"/tasks/{task_id}"
            else:
                path = f"/me/tasks/{task_id}/status"
            save("PATCH", path, {"status": next_status}, message)
        st.caption("Statusu nie można cofnąć.")

if is_manager:
    st.stop()

# Zakładka: Wolne zadania
with tab_free:
    if len(free_tasks) == 0:
        st.caption("Brak wolnych zadań w Twoich projektach.")
    else:
        rows = []
        free_titles = {}
        for task in free_tasks:
            rows.append(task_row(task))
            free_titles[task["task_id"]] = f"#{task['task_id']} {task['title']}"
        st.dataframe(rows, hide_index=True, width="stretch")

        task_id = st.selectbox(
            "Wolne zadanie", list(free_titles), format_func=free_titles.get, key="free_task"
        )
        task = reference.find_by_id(free_tasks, "task_id", task_id)
        show_description(task)
        if st.button("Pobierz zadanie", type="primary", key=f"claim_{task_id}"):
            message = f"Pobrano zadanie {task['title']}."
            save("POST", f"/me/tasks/{task_id}/claim", None, message)
