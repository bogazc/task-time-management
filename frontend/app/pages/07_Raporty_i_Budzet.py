from datetime import date
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    DATE_FORMAT,
    filter_selectbox,
    number_or_zero,
    page_header,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

user = require_login()
require_roles(user, [ROLE_ADMIN, ROLE_PM], "Raporty są dostępne dla kadry zarządzającej.")
page_header("Raporty i budżet", "Godziny, koszty i obłożenie pracowników")

try:
    projects = reference.projects()
except ApiError as error:
    stop_on_api_error(error)

# PM ma dostęp tylko do raportów projektów, których jest kierownikiem
project_names = {}
for project in projects:
    if user.is_admin or project["manager_id"] == user.employee_id:
        project_names[project["project_id"]] = project["name"]

if len(project_names) == 0:
    st.caption("Brak projektów, których jesteś kierownikiem.")
    st.stop()

tab_project, tab_workload = st.tabs(["Budżet projektu", "Obłożenie pracowników"])

# Zakładka: Budżet projektu
with tab_project:
    project_id = st.selectbox("Projekt", list(project_names), format_func=project_names.get)
    try:
        report = api_client.get(f"/reports/projects/{project_id}")
    except ApiError as error:
        stop_on_api_error(error)

    project_hours = number_or_zero(report["project_estimated_hours"])
    task_hours = number_or_zero(report["task_estimated_hours"])
    actual_hours = number_or_zero(report["actual_hours"])
    cost = number_or_zero(report["labor_cost"])

    column1, column2, column3, column4 = st.columns(4)
    column1.metric("Estymacja projektu (h)", f"{project_hours:g}")
    column2.metric("Estymacja zadań (h)", f"{task_hours:g}")
    column3.metric("Przepracowane (h)", f"{actual_hours:g}")
    column4.metric("Koszt pracy (zł)", f"{cost:.2f}")

    if project_hours == 0:
        st.caption("Projekt nie ma estymacji.")
    elif actual_hours > project_hours:
        st.warning(f"Przekroczono estymację projektu o {actual_hours - project_hours:g} h.")
    else:
        used = actual_hours / project_hours
        st.progress(used, text=f"Wykorzystano {used * 100:.0f}% godzin projektu")

    rows = []
    for task in report["tasks"]:
        estimated = number_or_zero(task["estimated_hours"])
        actual = number_or_zero(task["actual_hours"])
        rows.append(
            {
                "Zadanie": f"#{task['task_id']} {task['title']}",
                "Estymacja (h)": estimated,
                "Przepracowane (h)": actual,
                "Pozostało (h)": estimated - actual,
                "Koszt (zł)": number_or_zero(task["labor_cost"]),
            }
        )
    st.subheader("Zadania główne")
    if len(rows) == 0:
        st.caption("Brak zadań.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("Godziny podzadań są doliczone do zadania głównego.")

# Zakładka: Obłożenie pracowników
with tab_workload:
    column_from, column_to = st.columns(2)
    today = date.today()
    period_start = column_from.date_input("Od", today.replace(day=1), format=DATE_FORMAT)
    period_end = column_to.date_input("Do", today, format=DATE_FORMAT)
    path = f"/reports/workload?from={period_start}&to={period_end}"

    if user.is_admin:
        workload_project = filter_selectbox(
            st, "Projekt", project_names, "Wszystkie", key="workload_project"
        )
    else:
        workload_project = st.selectbox(
            "Projekt", list(project_names), format_func=project_names.get, key="workload_project"
        )
    if workload_project is not None:
        path = path + f"&project_id={workload_project}"

    try:
        people = api_client.get(path)
    except ApiError as error:
        stop_on_api_error(error)

    rows = []
    for person in people:
        rows.append(
            {
                "Pracownik": reference.person_name(person),
                "Alokacja (%)": person["current_allocation_percentage"],
                "Przepracowane (h)": number_or_zero(person["actual_hours"]),
                "Koszt (zł)": number_or_zero(person["labor_cost"]),
            }
        )
    if len(rows) == 0:
        st.caption("Brak pracowników w tym projekcie.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")
        st.caption("Godziny i koszt są z wybranego okresu, alokacja jest obecna.")
