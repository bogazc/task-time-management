from datetime import date
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    TASK_STATUS_LABELS,
    filter_selectbox,
    label,
    number_or_zero,
    page_header,
    save,
    save_changes,
    show_flash,
    stop_on_api_error,
    text_or_empty,
    todo_backend,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

NO_EMPLOYEE = 0  
TASK_STATUSES = list(TASK_STATUS_LABELS)

user = require_login()
require_roles(user, [ROLE_ADMIN, ROLE_PM], "Zadania są dostępne dla kadry zarządzającej.")
page_header("Backlog i Zadania", "Zadania i podzadania w projektach")
show_flash()

try:
    projects = reference.projects()
    technologies = reference.technologies()
except ApiError as error:
    stop_on_api_error(error)

if len(projects) == 0:
    st.caption("Najpierw dodaj projekt na stronie Projekty i Zespoły.")
    st.stop()

project_names = reference.names_by_id(projects, "project_id", "name")
project_id = st.selectbox("Projekt", list(project_names), format_func=project_names.get)
project = reference.find_by_id(projects, "project_id", project_id)

try:
    tasks = api_client.get_all(f"/projects/{project_id}/tasks")
    members = reference.project_members(project_id)
except ApiError as error:
    stop_on_api_error(error)

member_names = {}
for member in members:
    member_names[member["employee_id"]] = reference.person_name(member["employee"])

technology_names = {None: "Brak"}
for technology in technologies:
    technology_names[technology["technology_id"]] = technology["name"]

task_titles = reference.names_by_id(tasks, "task_id", "title")

def employees_text(employee_ids):
    if len(employee_ids) == 0:
        return "–"
    names = []
    for employee_id in employee_ids:
        names.append(member_names[employee_id])
    return ", ".join(names)

def task_row(task):
    return {
        "ID": task["task_id"],
        "Zadanie": task["title"],
        "Zadanie główne": task_titles.get(task["parent_task_id"], "–"),
        "Status": label(TASK_STATUS_LABELS, task["status"]),
        "Technologia": label(technology_names, task["required_technology_id"]),
        "Wykonawcy": employees_text(task["employee_ids"]),
        "Start": task["start_date"],
        "Termin": task["deadline"],
        "Estymacja (h)": number_or_zero(task["estimated_hours"]),
    }

def sum_hours(task_list):
    total = 0.0
    for task in task_list:
        total = total + number_or_zero(task["estimated_hours"])
    return total

def next_statuses(status):
    position = TASK_STATUSES.index(status)
    return TASK_STATUSES[position : position + 2]

def task_fields(task, statuses):
    title = st.text_input("Tytuł", task["title"])
    description = st.text_area("Opis", task["description"])
    employee_ids = st.multiselect(
        "Wykonawcy (członkowie zespołu)",
        list(member_names),
        default=task["employee_ids"],
        format_func=member_names.get,
    )
    status = st.selectbox(
        "Status",
        statuses,
        index=statuses.index(task["status"]),
        format_func=TASK_STATUS_LABELS.get,
    )
    technology_ids = list(technology_names)
    technology_id = st.selectbox(
        "Wymagana technologia",
        technology_ids,
        index=technology_ids.index(task["required_technology_id"]),
        format_func=technology_names.get,
    )
    start = st.date_input("Data rozpoczęcia", date.fromisoformat(task["start_date"]))
    deadline = st.date_input("Termin", date.fromisoformat(task["deadline"]))
    hours = st.number_input("Estymacja (h)", min_value=0.0, step=1.0, value=task["estimated_hours"])
    return {
        "title": title,
        "description": description,
        "employee_ids": sorted(employee_ids),
        "status": status,
        "required_technology_id": technology_id,
        "start_date": start.isoformat(),
        "deadline": deadline.isoformat(),
        "estimated_hours": hours,
    }

employee_filter_names = {NO_EMPLOYEE: "Bez wykonawcy"}
for employee_id in member_names:
    employee_filter_names[employee_id] = member_names[employee_id]

column_status, column_employee = st.columns(2)
filter_status = filter_selectbox(
    column_status, "Status", TASK_STATUS_LABELS, "Wszystkie", key="filter_task_status"
)
filter_employee = filter_selectbox(
    column_employee, "Wykonawca", employee_filter_names, "Wszyscy", key="filter_task_employee"
)

rows = []
for task in tasks:
    if filter_status is not None and task["status"] != filter_status:
        continue
    if filter_employee == NO_EMPLOYEE:
        if len(task["employee_ids"]) > 0:
            continue
    elif filter_employee is not None and filter_employee not in task["employee_ids"]:
        continue
    rows.append(task_row(task))
if len(rows) == 0:
    st.caption("Brak zadań.")
else:
    st.dataframe(rows, hide_index=True, width="stretch")

main_tasks = []
for task in tasks:
    if task["parent_task_id"] is None:
        main_tasks.append(task)
project_hours = number_or_zero(project["estimated_hours"])
st.caption(
    f"Suma estymacji zadań: {sum_hours(main_tasks):g} h, estymacja projektu: {project_hours:g} h. "
    f"Daty zadań muszą mieścić się w projekcie: {project['start_date']} – {project['deadline']}."
)
todo_backend("Pobieranie zadań")

# Dodawanie zadania głównego
with st.expander("Dodaj zadanie"):
    default_start = date.today().isoformat()
    if default_start < project["start_date"] or default_start > project["deadline"]:
        default_start = project["start_date"]
    empty_task = {
        "title": "",
        "description": "",
        "employee_ids": [],
        "status": "BACKLOG",
        "required_technology_id": None,
        "start_date": default_start,
        "deadline": project["deadline"],
        "estimated_hours": 0.0,
    }
    with st.form(f"add_task_{project_id}", clear_on_submit=True):
        new_task = task_fields(empty_task, TASK_STATUSES)
        if st.form_submit_button("Dodaj", type="primary"):
            message = f"Dodano zadanie {new_task['title']}."
            save("POST", f"/projects/{project_id}/tasks", new_task, message)

if len(tasks) == 0:
    st.stop()

st.divider()
task_labels = {}
for task in tasks:
    text = f"#{task['task_id']} {task['title']}"
    if task["parent_task_id"] is not None:
        text = text + f" (podzadanie #{task['parent_task_id']})"
    task_labels[task["task_id"]] = text

task_id = st.selectbox(
    "Zadanie", list(task_labels), format_func=task_labels.get, key=f"task_{project_id}"
)
task = reference.find_by_id(tasks, "task_id", task_id)

tab_data, tab_subtasks = st.tabs(["Dane zadania", "Podzadania"])

# Zakładka: Dane zadania
with tab_data:
    original = task.copy()
    original["employee_ids"] = sorted(task["employee_ids"])
    original["description"] = text_or_empty(task["description"])
    original["estimated_hours"] = number_or_zero(task["estimated_hours"])

    st.caption("Status można zmienić tylko o jeden krok do przodu, bez cofania.")
    with st.form(f"edit_task_{task_id}"):
        edited = task_fields(original, next_statuses(task["status"]))
        if st.form_submit_button("Zapisz", type="primary"):
            save_changes(f"/tasks/{task_id}", original, edited, "Zapisano zmiany zadania.")

    if st.button("Usuń zadanie", key=f"remove_task_{task_id}"):
        save("DELETE", f"/tasks/{task_id}", None, f"Usunięto zadanie {task['title']}.")

with tab_subtasks:
    if task["parent_task_id"] is not None:
        st.caption("To jest podzadanie – nie może mieć własnych podzadań.")
    else:
        subtasks = []
        rows = []
        for other_task in tasks:
            if other_task["parent_task_id"] == task_id:
                subtasks.append(other_task)
                rows.append(task_row(other_task))
        if len(rows) == 0:
            st.caption("Brak podzadań.")
        else:
            st.dataframe(rows, hide_index=True, width="stretch")

        free_hours = original["estimated_hours"] - sum_hours(subtasks)
        st.caption(f"Do rozdzielenia zostało {free_hours:g} h.")

        with st.expander("Dodaj podzadanie"):
            empty_subtask = {
                "title": "",
                "description": "",
                "employee_ids": [],
                "status": "BACKLOG",
                "required_technology_id": None,
                "start_date": task["start_date"],
                "deadline": task["deadline"],
                "estimated_hours": 0.0,
            }
            with st.form(f"add_subtask_{task_id}", clear_on_submit=True):
                new_subtask = task_fields(empty_subtask, TASK_STATUSES)
                if st.form_submit_button("Dodaj podzadanie", type="primary"):
                    message = f"Dodano podzadanie {new_subtask['title']}."
                    save("POST", f"/tasks/{task_id}/subtasks", new_subtask, message)
