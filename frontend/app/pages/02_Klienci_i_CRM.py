from datetime import date, datetime
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    CLIENT_STATUS_LABELS,
    DATE_FORMAT,
    INTERACTION_TYPE_LABELS,
    clickable_table,
    filter_selectbox,
    label,
    page_header,
    save,
    save_changes,
    show_flash,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

STATUS_HINTS = {
    "LEAD": "Rozmowy trwają. Klient stanie się aktywny po dodaniu pierwszego projektu.",
    "ACTIVE": "Współpraca trwa.",
    "INACTIVE": "Współpraca jest zakończona. Nie można dodać projektu dla tego klienta.",
}

user = require_login()
require_roles(user, [ROLE_ADMIN, ROLE_PM], "Klienci i CRM są dostępni dla kadry zarządzającej.")
page_header("Klienci i CRM", "Kartoteka klientów i historia kontaktów")
show_flash()

try:
    clients = reference.clients()
    projects = reference.projects()
    employees = reference.active_employees()
except ApiError as error:
    stop_on_api_error(error)

client_names = reference.names_by_id(clients, "client_id", "company_name")
employee_names = reference.employee_names(employees)
interaction_types = list(INTERACTION_TYPE_LABELS)

def client_list_text(interaction):
    names = []
    for client in interaction["clients"]:
        names.append(client["company_name"])
    return ", ".join(names)

def open_project_names(interaction):
    """Niezakończone projekty klientów, których dotyczy interakcja."""
    client_ids = []
    for client in interaction["clients"]:
        client_ids.append(client["client_id"])
    names = {}
    for project in projects:
        if project["client_id"] in client_ids and project["status"] != "COMPLETED":
            names[project["project_id"]] = project["name"]
    return names

def task_form(interaction, interaction_date):
    """Formularz zadania ze zgłoszenia klienta; zadanie trafia do backlogu."""
    interaction_id = interaction["interaction_id"]
    project_names = open_project_names(interaction)
    st.markdown("**Utwórz zadanie**")
    if len(project_names) == 0:
        st.caption("Klient nie ma otwartego projektu. Dodaj go na stronie Projekty i Zespoły.")
        return
    project_id = st.selectbox(
        "Projekt",
        list(project_names),
        format_func=project_names.get,
        key=f"task_project_{interaction_id}",
    )
    project = reference.find_by_id(projects, "project_id", project_id)
    default_start = date.today().isoformat()
    if default_start < project["start_date"] or default_start > project["deadline"]:
        default_start = project["start_date"]
    source = f"Zgłoszenie klienta {client_list_text(interaction)} z {interaction_date:%d.%m.%Y}:"

    with st.form(f"add_task_{interaction_id}_{project_id}", clear_on_submit=True):
        title = st.text_input("Tytuł")
        description = st.text_area("Opis", f"{source}\n{interaction['notes']}")
        column1, column2, column3 = st.columns(3)
        start = column1.date_input(
            "Data rozpoczęcia", date.fromisoformat(default_start), format=DATE_FORMAT
        )
        deadline = column2.date_input(
            "Termin", date.fromisoformat(project["deadline"]), format=DATE_FORMAT
        )
        hours = column3.number_input("Estymacja (h)", min_value=0.0, step=1.0)
        if st.form_submit_button("Dodaj do backlogu", type="primary"):
            new_task = {
                "title": title,
                "description": description,
                "start_date": start.isoformat(),
                "deadline": deadline.isoformat(),
                "estimated_hours": hours,
            }
            message = f"Dodano zadanie {title} do backlogu projektu {project['name']}."
            save("POST", f"/projects/{project_id}/tasks", new_task, message)

# key i on_change: po zapisie zostaje otwarta ta sama zakładka
tab_clients, tab_interactions = st.tabs(
    ["Klienci", "Interakcje"], key="client_tabs", on_change="rerun"
)

# Zakładka: Klienci
with tab_clients:
    column_status, column_search = st.columns(2)
    status = filter_selectbox(column_status, "Status", CLIENT_STATUS_LABELS, "Wszystkie")
    search = column_search.text_input("Szukaj (firma, osoba, e-mail)").strip().lower()

    rows = []
    shown_ids = []
    client_id = None
    for client in clients:
        if status is not None and client["status"] != status:
            continue
        text = client["company_name"] + " " + client["contact_person"] + " "
        text = text + client["contact_email"]
        if search not in text.lower():
            continue
        shown_ids.append(client["client_id"])
        rows.append(
            {
                "ID": client["client_id"],
                "Firma": client["company_name"],
                "Osoba kontaktowa": client["contact_person"],
                "E-mail": client["contact_email"],
                "Status": label(CLIENT_STATUS_LABELS, client["status"]),
            }
        )
    if len(rows) == 0:
        st.caption("Brak klientów.")
    else:
        st.caption("Kliknij klienta w tabeli, aby go edytować.")
        client_id = clickable_table(rows, shown_ids, "clients")

    # Dodawanie klienta
    with st.expander("Dodaj klienta"):
        st.caption("Nowy klient ma status „Lead”.")
        with st.form("add_client", clear_on_submit=True):
            column1, column2, column3 = st.columns(3)
            company = column1.text_input("Nazwa firmy")
            person = column2.text_input("Osoba kontaktowa")
            email = column3.text_input("E-mail kontaktowy")
            if st.form_submit_button("Dodaj", type="primary"):
                new_client = {
                    "company_name": company,
                    "contact_person": person,
                    "contact_email": email,
                }
                save("POST", "/clients", new_client, f"Dodano klienta {company}.")

    # Edycja klikniętego klienta
    client = reference.find_by_id(clients, "client_id", client_id)
    if client is not None:
        st.subheader(client["company_name"])
        status_name = CLIENT_STATUS_LABELS[client["status"]]
        st.write(f"Status: **{status_name}**. {STATUS_HINTS[client['status']]}")

        # Zmiana statusu; dezaktywować można tylko klienta bez otwartych projektów
        all_projects = 0
        open_projects = 0
        for project in projects:
            if project["client_id"] == client_id:
                all_projects = all_projects + 1
                if project["status"] != "COMPLETED":
                    open_projects = open_projects + 1

        new_status = None
        step_key = f"{client_id}_{client['status']}"
        with st.container(horizontal=True):
            if client["status"] == "LEAD" and st.button("Aktywuj", key=f"activate_{step_key}"):
                new_status = "ACTIVE"
            if client["status"] == "INACTIVE":
                if st.button("Przywróć", key=f"restore_{step_key}"):
                    if all_projects > 0:
                        new_status = "ACTIVE"
                    else:
                        new_status = "LEAD"
            else:
                blocked = open_projects > 0
                clicked = st.button("Dezaktywuj", key=f"deactivate_{step_key}", disabled=blocked)
                if clicked and not blocked:
                    new_status = "INACTIVE"
        if client["status"] != "INACTIVE" and open_projects > 0:
            st.caption(
                f"Klienta dezaktywujesz po zakończeniu jego projektów. Otwarte: {open_projects}."
            )
        if new_status is not None:
            new_name = CLIENT_STATUS_LABELS[new_status]
            message = f"Klient {client['company_name']} ma teraz status: {new_name}."
            save("PATCH", f"/clients/{client_id}", {"status": new_status}, message)

        # Nazwa formularza zawiera ID klienta, żeby pola wypełniły się jego danymi.
        with st.form(f"edit_client_{client_id}"):
            column1, column2, column3 = st.columns(3)
            company = column1.text_input("Nazwa firmy", client["company_name"])
            person = column2.text_input("Osoba kontaktowa", client["contact_person"])
            email = column3.text_input("E-mail kontaktowy", client["contact_email"])
            if st.form_submit_button("Zapisz", type="primary"):
                edited = {
                    "company_name": company,
                    "contact_person": person,
                    "contact_email": email,
                }
                save_changes(f"/clients/{client_id}", client, edited, "Zapisano zmiany.")

# Zakładka: Interakcje
with tab_interactions:
    column_client, column_type = st.columns(2)
    filter_client = filter_selectbox(column_client, "Klient", client_names, "Wszyscy")
    filter_type = filter_selectbox(column_type, "Typ", INTERACTION_TYPE_LABELS, "Wszystkie")

    try:
        # Te filtry obsługuje backend – przekazujemy je w zapytaniu.
        filters = {"client_id": filter_client, "interaction_type": filter_type}
        interactions = api_client.get_all("/client-interactions", filters)
    except ApiError as error:
        stop_on_api_error(error)

    rows = []
    interaction_ids = []
    interaction_id = None
    for interaction in interactions:
        interaction_ids.append(interaction["interaction_id"])
        participant_list = []
        for participant in interaction["participants"]:
            participant_list.append(reference.person_name(participant))

        interaction_date = datetime.fromisoformat(interaction["interaction_date"][:16])
        rows.append(
            {
                "Data i godzina": interaction_date,
                "Typ": label(INTERACTION_TYPE_LABELS, interaction["interaction_type"]),
                "Klienci": client_list_text(interaction),
                "Uczestnicy": ", ".join(participant_list),
                "Dodał": reference.person_name(interaction["created_by"]),
                "Notatka": interaction["notes"],
            }
        )
    if len(rows) == 0:
        st.caption("Brak interakcji.")
    else:
        st.caption("Kliknij interakcję, aby ją zobaczyć. Ze zgłoszenia zmiany utworzysz zadanie.")
        interaction_id = clickable_table(rows, interaction_ids, "interactions")

    # Dodawanie interakcji
    with st.expander("Dodaj interakcję"):
        with st.form("add_interaction", clear_on_submit=True):
            column1, column2, column3 = st.columns(3)
            interaction_type = column1.selectbox(
                "Typ", interaction_types, format_func=INTERACTION_TYPE_LABELS.get
            )
            client_ids = column2.multiselect(
                "Klienci",
                list(client_names),
                format_func=client_names.get,
                placeholder="Wybierz klientów",
            )
            participant_ids = column3.multiselect(
                "Uczestnicy",
                list(employee_names),
                format_func=employee_names.get,
                placeholder="Wybierz osoby",
            )
            notes = st.text_area("Notatka")
            if st.form_submit_button("Dodaj", type="primary"):
                if len(client_ids) == 0:
                    st.error("Wybierz co najmniej jednego klienta.")
                else:
                    new_interaction = {
                        "interaction_type": interaction_type,
                        "notes": notes,
                        "client_ids": client_ids,
                        "participant_employee_ids": participant_ids,
                    }
                    save("POST", "/client-interactions", new_interaction, "Dodano interakcję.")

    # Kliknięta interakcja
    interaction = reference.find_by_id(interactions, "interaction_id", interaction_id)
    if interaction is not None:
        interaction_date = datetime.fromisoformat(interaction["interaction_date"][:16])
        type_name = label(INTERACTION_TYPE_LABELS, interaction["interaction_type"])
        st.subheader(f"{type_name} z {interaction_date:%d.%m.%Y}")
        st.caption(client_list_text(interaction))
        st.text(interaction["notes"])
        if interaction["interaction_type"] == "CHANGE_REQUEST":
            task_form(interaction, interaction_date)
