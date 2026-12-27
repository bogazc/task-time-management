from datetime import date, timedelta
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    COMPLEXITY_LABELS,
    DATE_FORMAT,
    PROJECT_ROLE_LABELS,
    PROJECT_STATUS_LABELS,
    TECHNOLOGY_CATEGORY_LABELS,
    clickable_table,
    confirm_delete,
    filter_selectbox,
    flash_success,
    label,
    number_or_zero,
    page_header,
    save,
    save_changes,
    show_api_error,
    show_flash,
    stop_on_api_error,
    text_or_empty,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

STATUS_HINTS = {
    "PLANNING": "Zbierz zespół, dodaj zadania i rozpocznij projekt.",
    "IN_PROGRESS": "Zespół pracuje nad zadaniami.",
    "ON_HOLD": "Prace są przerwane do czasu wznowienia.",
    "COMPLETED": "Wszystkie prace są zakończone.",
}
# Możliwe kroki: nazwa przycisku i status, który ustawia
NEXT_STEPS = {
    "PLANNING": [{"button": "Rozpocznij", "status": "IN_PROGRESS"}],
    "IN_PROGRESS": [
        {"button": "Wstrzymaj", "status": "ON_HOLD"},
        {"button": "Zakończ", "status": "COMPLETED"},
    ],
    "ON_HOLD": [{"button": "Wznów", "status": "IN_PROGRESS"}],
    "COMPLETED": [{"button": "Wznów", "status": "IN_PROGRESS"}],
}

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


def wanted_skills_text(employee, wanted_ids):
    """Poziomy pracownika tylko w wybranych technologiach, np. "Python 4, React 3"."""
    parts = []
    for skill in employee["skills"]:
        if skill["technology_id"] in wanted_ids:
            parts.append(f"{tech_names[skill['technology_id']]} {skill['proficiency_level']}")
    return ", ".join(parts)


def add_project(new_project):
    """Dodaje projekt; klient ze statusem „Lead” staje się wtedy aktywny."""
    try:
        api_client.request("POST", "/projects", json=new_project)
    except ApiError as error:
        show_api_error(error)
        return
    message = f"Dodano projekt {new_project['name']}."
    client = reference.find_by_id(clients, "client_id", new_project["client_id"])
    if client["status"] == "LEAD":
        message = f"{message} Klient {client['company_name']} jest teraz aktywny."
        save("PATCH", f"/clients/{client['client_id']}", {"status": "ACTIVE"}, message)
    else:
        flash_success(message)
        st.rerun()


# Lista projektów
column_status, column_client = st.columns(2)
filter_status = filter_selectbox(
    column_status, "Status", PROJECT_STATUS_LABELS, "Wszystkie", key="filter_status"
)
filter_client = filter_selectbox(
    column_client, "Klient", client_names, "Wszyscy", key="filter_client"
)

rows = []
shown_ids = []
project_id = None
for project in projects:
    if filter_status is not None and project["status"] != filter_status:
        continue
    if filter_client is not None and project["client_id"] != filter_client:
        continue
    shown_ids.append(project["project_id"])
    rows.append(
        {
            "ID": project["project_id"],
            "Projekt": project["name"],
            "Klient": client_names.get(project["client_id"], "–"),
            "Kierownik": person(project["manager_id"]),
            "Złożoność": label(COMPLEXITY_LABELS, project["complexity_level"]),
            "Status": label(PROJECT_STATUS_LABELS, project["status"]),
            "Start": date.fromisoformat(project["start_date"]),
            "Termin": date.fromisoformat(project["deadline"]),
            "Estymacja (h)": number_or_zero(project["estimated_hours"]),
        }
    )
if len(rows) == 0:
    st.caption("Brak projektów.")
else:
    st.caption("Kliknij projekt w tabeli, aby zobaczyć szczegóły i go edytować.")
    project_id = clickable_table(rows, shown_ids, "projects")

# Dodawanie projektu (tylko dla klientów, którzy nie są nieaktywni)
active_client_ids = []
for client in clients:
    if client["status"] != "INACTIVE":
        active_client_ids.append(client["client_id"])

managers = list(employee_names)

with st.expander("Dodaj projekt"):
    st.caption("Nowy projekt ma status „Planowanie”.")
    if len(active_client_ids) == 0:
        st.caption("Najpierw dodaj aktywnego klienta na stronie Klienci i CRM.")
    else:
        with st.form("add_project", clear_on_submit=True):
            name = st.text_input("Nazwa")
            description = st.text_area("Opis")
            column1, column2 = st.columns(2)
            client_id = column1.selectbox("Klient", active_client_ids, format_func=client_names.get)
            # Domyślnie kierownikiem jest zalogowany użytkownik.
            manager_id = column2.selectbox(
                "Kierownik",
                managers,
                index=position_in_list(managers, user.employee_id),
                format_func=employee_names.get,
            )
            complexity = column1.selectbox(
                "Złożoność", complexities, format_func=COMPLEXITY_LABELS.get
            )
            hours = column2.number_input("Estymacja (h)", min_value=0.0, step=10.0)
            start = column1.date_input("Data rozpoczęcia", date.today(), format=DATE_FORMAT)
            deadline = column2.date_input(
                "Termin", date.today() + timedelta(days=30), format=DATE_FORMAT
            )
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
                }
                add_project(new_project)

# Szczegóły klikniętego projektu
project = reference.find_by_id(projects, "project_id", project_id)
if project is None:
    st.stop()
st.subheader(project["name"])
status_name = PROJECT_STATUS_LABELS[project["status"]]
st.write(f"Status: **{status_name}**. {STATUS_HINTS[project['status']]}")

# Zmiana statusu; zakończyć można tylko projekt bez otwartych zadań
open_tasks = 0
if project["status"] == "IN_PROGRESS":
    try:
        for task in api_client.get_all(f"/projects/{project_id}/tasks"):
            if task["status"] != "DONE":
                open_tasks = open_tasks + 1
    except ApiError as error:
        stop_on_api_error(error)

client = reference.find_by_id(clients, "client_id", project["client_id"])
client_inactive = client["status"] == "INACTIVE"

new_status = None
with st.container(horizontal=True):
    for step in NEXT_STEPS[project["status"]]:
        blocked = False
        if step["status"] == "COMPLETED" and open_tasks > 0:
            blocked = True
        if step["status"] == "IN_PROGRESS" and client_inactive:
            blocked = True
        step_key = f"step_{project_id}_{project['status']}_{step['status']}"
        if st.button(step["button"], key=step_key, disabled=blocked) and not blocked:
            new_status = step["status"]
if open_tasks > 0:
    st.caption(f"Projekt zakończysz, gdy wszystkie zadania będą zrobione. Otwarte: {open_tasks}.")
if client_inactive:
    st.caption("Klient jest nieaktywny. Przywróć go na stronie Klienci i CRM.")
if new_status is not None:
    new_name = PROJECT_STATUS_LABELS[new_status]
    message = f"Projekt {project['name']} ma teraz status: {new_name}."
    save("PATCH", f"/projects/{project_id}", {"status": new_status}, message)

# key i on_change: po zapisie zostaje otwarta ta sama zakładka
tab_data, tab_team, tab_tech = st.tabs(
    ["Dane projektu", "Zespół", "Technologie"],
    key=f"project_tabs_{project_id}",
    on_change="rerun",
)

# Zakładka: Dane projektu
with tab_data:
    original = project.copy()
    original["description"] = text_or_empty(project["description"])
    original["estimated_hours"] = number_or_zero(project["estimated_hours"])

    client_ids = list(client_names)
    with st.form(f"edit_project_{project_id}"):
        name = st.text_input("Nazwa", project["name"])
        description = st.text_area("Opis", original["description"])
        column1, column2 = st.columns(2)
        client_id = column1.selectbox(
            "Klient",
            client_ids,
            index=client_ids.index(project["client_id"]),
            format_func=client_names.get,
        )
        manager_id = column2.selectbox(
            "Kierownik",
            managers,
            index=position_in_list(managers, project["manager_id"]),
            format_func=employee_names.get,
        )
        complexity = column1.selectbox(
            "Złożoność",
            complexities,
            index=complexities.index(project["complexity_level"]),
            format_func=COMPLEXITY_LABELS.get,
        )
        hours = column2.number_input(
            "Estymacja (h)", min_value=0.0, step=10.0, value=original["estimated_hours"]
        )
        start = column1.date_input(
            "Data rozpoczęcia", date.fromisoformat(project["start_date"]), format=DATE_FORMAT
        )
        deadline = column2.date_input(
            "Termin", date.fromisoformat(project["deadline"]), format=DATE_FORMAT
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
    member_id = None
    for member in members:
        member_ids.append(member["employee_id"])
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
        st.caption("Kliknij osobę w tabeli, aby ją edytować albo usunąć z zespołu.")
        member_id = clickable_table(rows, member_ids, f"members_{project_id}")

    # Kandydaci: aktywni pracownicy spoza zespołu, z informacją, ile procent już mają zajęte.
    candidate_names = {}
    for employee_id in employee_names:
        if employee_id not in member_ids:
            busy = allocation.get(employee_id, 0)
            candidate_names[employee_id] = f"{employee_names[employee_id]} (zajęty {busy}%)"

    with st.expander("Dodaj do zespołu"):
        if len(candidate_names) == 0:
            st.caption("Wszyscy aktywni pracownicy są już w zespole.")

        # Wybrane kompetencje zawężają listę osób w formularzu
        column_skills, column_level = st.columns([3, 1])
        wanted_ids = column_skills.multiselect(
            "Potrzebne kompetencje",
            list(tech_names),
            format_func=tech_names.get,
            placeholder="Dowolne",
            key=f"wanted_skills_{project_id}",
        )
        min_level = column_level.number_input(
            "Minimalny poziom", min_value=1, max_value=5, key=f"min_level_{project_id}"
        )
        if len(wanted_ids) > 0:
            try:
                filters = {"technology_ids": wanted_ids, "min_proficiency": min_level}
                found = api_client.get_all("/employees/competency-search", filters)
            except ApiError as error:
                stop_on_api_error(error)
            rows = []
            matching_names = {}
            for employee in found:
                employee_id = employee["employee_id"]
                if employee_id in candidate_names:
                    matching_names[employee_id] = candidate_names[employee_id]
                    rows.append(
                        {
                            "Pracownik": reference.person_name(employee),
                            "Kompetencje": wanted_skills_text(employee, wanted_ids),
                            "Zajęty (%)": allocation.get(employee_id, 0),
                        }
                    )
            candidate_names = matching_names
            if len(rows) == 0:
                st.caption("Nikt spoza zespołu nie ma tych kompetencji na wybranym poziomie.")
            else:
                st.dataframe(rows, hide_index=True, width="stretch")

        if len(candidate_names) > 0:
            with st.form(f"add_member_{project_id}"):
                column1, column2, column3 = st.columns(3)
                employee_id = column1.selectbox(
                    "Pracownik", list(candidate_names), format_func=candidate_names.get
                )
                role = column2.selectbox(
                    "Rola w projekcie", project_roles, format_func=PROJECT_ROLE_LABELS.get
                )
                percent = column3.number_input("Alokacja (%)", min_value=1, max_value=100, value=50)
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

    # Edycja klikniętej osoby
    member = reference.find_by_id(members, "employee_id", member_id)
    if member is not None:
        member_name = reference.person_name(member["employee"])
        member_path = f"/projects/{project_id}/members/{member_id}"
        st.markdown(f"**{member_name}**")

        with st.form(f"edit_member_{project_id}_{member_id}"):
            column1, column2 = st.columns(2)
            role = column1.selectbox(
                "Rola w projekcie",
                project_roles,
                index=project_roles.index(member["project_role"]),
                format_func=PROJECT_ROLE_LABELS.get,
            )
            percent = column2.number_input(
                "Alokacja (%)",
                min_value=1,
                max_value=100,
                value=member["allocation_percentage"],
            )
            if st.form_submit_button("Zapisz", type="primary"):
                edited = {"project_role": role, "allocation_percentage": percent}
                save_changes(member_path, member, edited, "Zapisano zmiany w zespole.")

        if st.button("Usuń z zespołu", key=f"remove_member_{project_id}_{member_id}"):
            confirm_delete(
                f"Czy na pewno chcesz usunąć {member_name} z zespołu?",
                member_path,
                f"Usunięto {member_name} z zespołu.",
            )

# Zakładka: Technologie
with tab_tech:
    try:
        recommendations = api_client.get(f"/projects/{project_id}/technologies")
    except ApiError as error:
        stop_on_api_error(error)

    rows = []
    recommendation_names = {}
    selected_technology_id = None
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
        st.caption("Kliknij technologię w tabeli, aby zmienić notatki albo ją usunąć.")
        selected_technology_id = clickable_table(
            rows, list(recommendation_names), f"technologies_{project_id}"
        )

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

    # Edycja klikniętej technologii
    recommendation = reference.find_by_id(recommendations, "technology_id", selected_technology_id)
    if recommendation is not None:
        technology_name = recommendation["technology"]["name"]
        technology_path = f"/projects/{project_id}/technologies/{selected_technology_id}"
        st.markdown(f"**{technology_name}**")

        with st.form(f"edit_tech_{project_id}_{selected_technology_id}"):
            notes = st.text_area(
                "Notatki architekta", text_or_empty(recommendation["architect_notes"])
            )
            if st.form_submit_button("Zapisz", type="primary"):
                save("PATCH", technology_path, {"architect_notes": notes}, "Zapisano notatki.")

        if st.button("Usuń technologię", key=f"remove_tech_{project_id}_{selected_technology_id}"):
            confirm_delete(
                f"Czy na pewno chcesz usunąć {technology_name} z rekomendacji?",
                technology_path,
                f"Usunięto {technology_name} z rekomendacji.",
            )
