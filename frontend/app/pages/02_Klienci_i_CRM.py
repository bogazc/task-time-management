from datetime import datetime
import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    CLIENT_STATUS_LABELS,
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

user = require_login()
require_roles(user, [ROLE_ADMIN, ROLE_PM], "Klienci i CRM są dostępni dla kadry zarządzającej.")
page_header("Klienci i CRM", "Kartoteka klientów i historia kontaktów")
show_flash()

try:
    clients = reference.clients()
    employees = reference.active_employees()
except ApiError as error:
    stop_on_api_error(error)

client_names = reference.names_by_id(clients, "client_id", "company_name")
employee_names = reference.employee_names(employees)
client_statuses = list(CLIENT_STATUS_LABELS)
interaction_types = list(INTERACTION_TYPE_LABELS)
DATETIME_COLUMN = st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm")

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
        with st.form("add_client", clear_on_submit=True):
            column1, column2 = st.columns(2)
            company = column1.text_input("Nazwa firmy")
            person = column2.text_input("Osoba kontaktowa")
            email = column1.text_input("E-mail kontaktowy")
            new_status = column2.selectbox(
                "Status", client_statuses, format_func=CLIENT_STATUS_LABELS.get
            )
            if st.form_submit_button("Dodaj", type="primary"):
                new_client = {
                    "company_name": company,
                    "contact_person": person,
                    "contact_email": email,
                    "status": new_status,
                }
                save("POST", "/clients", new_client, f"Dodano klienta {company}.")

    # Edycja klikniętego klienta
    client = reference.find_by_id(clients, "client_id", client_id)
    if client is not None:
        st.subheader(client["company_name"])
        # Nazwa formularza zawiera ID klienta, żeby pola wypełniły się jego danymi.
        with st.form(f"edit_client_{client_id}"):
            column1, column2 = st.columns(2)
            company = column1.text_input("Nazwa firmy", client["company_name"])
            person = column2.text_input("Osoba kontaktowa", client["contact_person"])
            email = column1.text_input("E-mail kontaktowy", client["contact_email"])
            new_status = column2.selectbox(
                "Status",
                client_statuses,
                index=client_statuses.index(client["status"]),
                format_func=CLIENT_STATUS_LABELS.get,
            )
            if st.form_submit_button("Zapisz", type="primary"):
                edited = {
                    "company_name": company,
                    "contact_person": person,
                    "contact_email": email,
                    "status": new_status,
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
    for interaction in interactions:
        client_list = []
        for interaction_client in interaction["clients"]:
            client_list.append(interaction_client["company_name"])
        participant_list = []
        for participant in interaction["participants"]:
            participant_list.append(reference.person_name(participant))

        interaction_date = datetime.fromisoformat(interaction["interaction_date"][:16])
        rows.append(
            {
                "Data": interaction_date,
                "Typ": label(INTERACTION_TYPE_LABELS, interaction["interaction_type"]),
                "Klienci": ", ".join(client_list),
                "Uczestnicy": ", ".join(participant_list),
                "Dodał": reference.person_name(interaction["created_by"]),
                "Notatka": interaction["notes"],
            }
        )
    if len(rows) == 0:
        st.caption("Brak interakcji.")
    else:
        st.dataframe(
            rows, hide_index=True, width="stretch", column_config={"Data": DATETIME_COLUMN}
        )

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
