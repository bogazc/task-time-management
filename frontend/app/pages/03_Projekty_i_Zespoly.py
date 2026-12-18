from datetime import date, timedelta
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    COMPLEXITY_LABELS,
    PROJECT_ROLE_LABELS,
    PROJECT_STATUS_LABELS,
    TECHNOLOGY_CATEGORY_LABELS,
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

user = require_login()
require_roles(user, [ROLE_ADMIN, ROLE_PM], "Projekty są dostępne dla kadry zarządzającej.")
page_header("Projekty i Zespoły", "Projekty, zespoły projektowe i rekomendowane technologie")
show_flash()

try:
    projects = reference.projects()
    clients = reference.clients()
    employees = reference.active_employees()
    technologies = reference.technologies()
except ApiError as error:
    stop_on_api_error(error)

client_names = reference.names_by_id(clients, "client_id", "company_name")
employee_names = reference.employee_names(employees)
tech_names = reference.names_by_id(technologies, "technology_id", "name")
project_statuses = list(PROJECT_STATUS_LABELS)
complexities = list(COMPLEXITY_LABELS)
project_roles = list(PROJECT_ROLE_LABELS)


def person(employee_id):
    """Imię i nazwisko pracownika; nieaktywnych nie ma na liście, więc pokazujemy ID."""
    if employee_id in employee_names:
        return employee_names[employee_id]
    return f"Pracownik #{employee_id}"


def position_in_list(items, value):
    """Pozycja wartości na liście (do zaznaczenia jej w selectboxie) albo 0, gdy jej nie ma."""
    if value in items:
        return items.index(value)
    return 0


# Lista projektów
column_status, column_client = st.columns(2)
filter_status = filter_selectbox(
    column_status, "Status", PROJECT_STATUS_LABELS, "Wszystkie", key="filter_status"
)
filter_client = filter_selectbox(
    column_client, "Klient", client_names, "Wszyscy", key="filter_client"
)

rows = []
for project in projects:
    if filter_status is not None and project["status"] != filter_status:
        continue
    if filter_client is not None and project["client_id"] != filter_client:
        continue
    rows.append(
        {
            "ID": project["project_id"],
            "Projekt": project["name"],
            "Klient": client_names.get(project["client_id"], "–"),
            "Kierownik": person(project["manager_id"]),
            "Złożoność": label(COMPLEXITY_LABELS, project["complexity_level"]),
            "Status": label(PROJECT_STATUS_LABELS, project["status"]),
            "Start": project["start_date"],
            "Termin": project["deadline"],
            "Estymacja (h)": number_or_zero(project["estimated_hours"]),
        }
    )
if len(rows) == 0:
    st.caption("Brak projektów.")
else:
    st.dataframe(rows, hide_index=True, width="stretch")

# Dodawanie projektu (tylko dla klientów, którzy nie są nieaktywni)
active_client_ids = []
for client in clients:
    if client["status"] != "INACTIVE":
        active_client_ids.append(client["client_id"])

managers = list(employee_names)

with st.expander("Dodaj projekt"):
    if len(active_client_ids) == 0:
        st.caption("Najpierw dodaj aktywnego klienta na stronie Klienci i CRM.")
    else:
        with st.form("add_project", clear_on_submit=True):
            name = st.text_input("Nazwa")
            description = st.text_area("Opis")
            client_id = st.selectbox("Klient", active_client_ids, format_func=client_names.get)
            # Domyślnie kierownikiem jest zalogowany użytkownik.
            manager_id = st.selectbox(
                "Kierownik",
                managers,
                index=position_in_list(managers, user.employee_id),
                format_func=employee_names.get,
            )
            complexity = st.selectbox("Złożoność", complexities, format_func=COMPLEXITY_LABELS.get)
            hours = st.number_input("Estymacja (h)", min_value=0.0, step=10.0)
            start = st.date_input("Data rozpoczęcia", date.today())
            deadline = st.date_input("Termin", date.today() + timedelta(days=30))
            status = st.selectbox("Status", project_statuses, format_func=PROJECT_STATUS_LABELS.get)
            if st.form_submit_button("Dodaj", type="primary"):
                new_project = {
                    "name": name,
                    "description": description,
                    "client_id": client_id,
                    "manager_id": manager_id,
                    "complexity_level": complexity,
                    "estimated_hours": hours,
                    "start_date": start.isoformat(),
                    "deadline": deadline.isoformat(),
                    "status": status,
                }
                save("POST", "/projects", new_project, f"Dodano projekt {name}.")

if len(projects) == 0:
    st.stop()

# Szczegóły wybranego projektu
st.divider()
project_names = reference.names_by_id(projects, "project_id", "name")
project_id = st.selectbox("Projekt", list(project_names), format_func=project_names.get)
project = reference.find_by_id(projects, "project_id", project_id)

tab_data, tab_team, tab_tech = st.tabs(["Dane projektu", "Zespół", "Technologie"])

# Zakładka: Dane projektu
with tab_data:
    original = project.copy()
    original["description"] = text_or_empty(project["description"])
    original["estimated_hours"] = number_or_zero(project["estimated_hours"])

    client_ids = list(client_names)
    with st.form(f"edit_project_{project_id}"):
        name = st.text_input("Nazwa", project["name"])
        description = st.text_area("Opis", original["description"])
        client_id = st.selectbox(
            "Klient",
            client_ids,
            index=client_ids.index(project["client_id"]),
            format_func=client_names.get,
        )
        manager_id = st.selectbox(
            "Kierownik",
            managers,
            index=position_in_list(managers, project["manager_id"]),
            format_func=employee_names.get,
        )
        complexity = st.selectbox(
            "Złożoność",
            complexities,
            index=complexities.index(project["complexity_level"]),
            format_func=COMPLEXITY_LABELS.get,
        )
        hours = st.number_input(
            "Estymacja (h)", min_value=0.0, step=10.0, value=original["estimated_hours"]
        )
        start = st.date_input("Data rozpoczęcia", date.fromisoformat(project["start_date"]))
        deadline = st.date_input("Termin", date.fromisoformat(project["deadline"]))
        status = st.selectbox(
            "Status",
            project_statuses,
            index=project_statuses.index(project["status"]),
            format_func=PROJECT_STATUS_LABELS.get,
        )
        if st.form_submit_button("Zapisz", type="primary"):
            edited = {
                "name": name,
                "description": description,
                "client_id": client_id,
                "manager_id": manager_id,
                "complexity_level": complexity,
                "estimated_hours": hours,
                "start_date": start.isoformat(),
                "deadline": deadline.isoformat(),
                "status": status,
            }
            save_changes(f"/projects/{project_id}", original, edited, "Zapisano zmiany projektu.")

# Zakładka: Zespół
with tab_team:
    try:
        members = reference.project_members(project_id)
        allocation = reference.allocation_by_employee(projects)
    except ApiError as error:
        stop_on_api_error(error)

    rows = []
    member_ids = []
    member_names = {}
    for member in members:
        member_ids.append(member["employee_id"])
        member_names[member["employee_id"]] = reference.person_name(member["employee"])
        rows.append(
            {
                "Pracownik": reference.person_name(member["employee"]),
                "Rola w projekcie": label(PROJECT_ROLE_LABELS, member["project_role"]),
                "Alokacja w projekcie (%)": member["allocation_percentage"],
                "Łączna alokacja (%)": allocation.get(member["employee_id"], 0),
            }
        )
    if len(rows) == 0:
        st.caption("Zespół jest pusty.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")
    todo_backend("Dobór kompetencji")

    # Kandydaci: aktywni pracownicy spoza zespołu, z informacją, ile procent już mają zajęte.
    candidate_names = {}
    for employee_id in employee_names:
        if employee_id not in member_ids:
            busy = allocation.get(employee_id, 0)
            candidate_names[employee_id] = f"{employee_names[employee_id]} (zajęty {busy}%)"

    with st.expander("Dodaj do zespołu"):
        if len(candidate_names) == 0:
            st.caption("Wszyscy aktywni pracownicy są już w zespole.")
        else:
            with st.form(f"add_member_{project_id}"):
                employee_id = st.selectbox(
                    "Pracownik", list(candidate_names), format_func=candidate_names.get
                )
                role = st.selectbox(
                    "Rola w projekcie", project_roles, format_func=PROJECT_ROLE_LABELS.get
                )
                percent = st.number_input("Alokacja (%)", min_value=1, max_value=100, value=50)
                if st.form_submit_button("Dodaj", type="primary"):
                    new_member = {
                        "employee_id": employee_id,
                        "project_role": role,
                        "allocation_percentage": percent,
                    }
                    save(
                        "POST",
                        f"/projects/{project_id}/members",
                        new_member,
                        "Dodano osobę do zespołu.",
                    )

    if len(members) > 0:
        with st.expander("Zmień lub usuń członka zespołu"):
            member_id = st.selectbox(
                "Członek zespołu", list(member_names), format_func=member_names.get
            )
            member = reference.find_by_id(members, "employee_id", member_id)
            member_path = f"/projects/{project_id}/members/{member_id}"

            with st.form(f"edit_member_{project_id}_{member_id}"):
                role = st.selectbox(
                    "Rola w projekcie",
                    project_roles,
                    index=project_roles.index(member["project_role"]),
                    format_func=PROJECT_ROLE_LABELS.get,
                )
                percent = st.number_input(
                    "Alokacja (%)",
                    min_value=1,
                    max_value=100,
                    value=member["allocation_percentage"],
                )
                if st.form_submit_button("Zapisz", type="primary"):
                    edited = {"project_role": role, "allocation_percentage": percent}
                    save_changes(member_path, member, edited, "Zapisano zmiany w zespole.")

            if st.button("Usuń z zespołu", key=f"remove_member_{project_id}_{member_id}"):
                message = f"Usunięto {member_names[member_id]} z zespołu."
                save("DELETE", member_path, None, message)

# Zakładka: Technologie
with tab_tech:
    try:
        recommendations = api_client.get(f"/projects/{project_id}/technologies")
    except ApiError as error:
        stop_on_api_error(error)

    rows = []
    recommendation_names = {}
    for recommendation in recommendations:
        technology = recommendation["technology"]
        recommendation_names[recommendation["technology_id"]] = technology["name"]
        rows.append(
            {
                "Technologia": technology["name"],
                "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, technology["category"]),
                "Notatki architekta": text_or_empty(recommendation["architect_notes"]),
            }
        )
    if len(rows) == 0:
        st.caption("Brak rekomendowanych technologii.")
    else:
        st.dataframe(rows, hide_index=True, width="stretch")

    # Do dodania są tylko technologie, których projekt jeszcze nie ma.
    free_technologies = []
    for technology_id in tech_names:
        if technology_id not in recommendation_names:
            free_technologies.append(technology_id)

    with st.expander("Dodaj technologię"):
        if len(free_technologies) == 0:
            st.caption("Wszystkie technologie z katalogu są już dodane.")
        else:
            with st.form(f"add_tech_{project_id}"):
                technology_id = st.selectbox(
                    "Technologia", free_technologies, format_func=tech_names.get
                )
                notes = st.text_area("Notatki architekta")
                if st.form_submit_button("Dodaj", type="primary"):
                    new_recommendation = {"technology_id": technology_id, "architect_notes": notes}
                    save(
                        "POST",
                        f"/projects/{project_id}/technologies",
                        new_recommendation,
                        "Dodano technologię.",
                    )

    if len(recommendations) > 0:
        with st.expander("Zmień lub usuń technologię"):
            technology_id = st.selectbox(
                "Rekomendacja",
                list(recommendation_names),
                format_func=recommendation_names.get,
            )
            recommendation = reference.find_by_id(recommendations, "technology_id", technology_id)
            technology_path = f"/projects/{project_id}/technologies/{technology_id}"

            with st.form(f"edit_tech_{project_id}_{technology_id}"):
                notes = st.text_area(
                    "Notatki architekta", text_or_empty(recommendation["architect_notes"])
                )
                if st.form_submit_button("Zapisz", type="primary"):
                    save("PATCH", technology_path, {"architect_notes": notes}, "Zapisano notatki.")

            if st.button("Usuń technologię", key=f"remove_tech_{project_id}_{technology_id}"):
                message = f"Usunięto {recommendation_names[technology_id]} z rekomendacji."
                save("DELETE", technology_path, None, message)
