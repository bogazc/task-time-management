import streamlit as st

from components.auth_guard import require_login, require_roles
from components.ui import (
    CLIENT_STATUS_LABELS,
    INTERACTION_TYPE_LABELS,
    flash_success,
    label,
    page_header,
    show_api_error,
    show_flash,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

user = require_login()
require_roles(user, (ROLE_ADMIN, ROLE_PM), "Klienci i CRM są dostępni dla kadry zarządzającej.")
page_header("Klienci i CRM", "Kartoteka klientów i historia kontaktów")
show_flash()

try:
    clients = reference.clients()
    employees = reference.active_employees()
except ApiError as error:
    stop_on_api_error(error)

client_names = {c["client_id"]: c["company_name"] for c in clients}
employee_names = {e["employee_id"]: reference.person_name(e) for e in employees}


def save(method: str, path: str, data: dict, message: str) -> None:
    """Wysyła formularz do API; po sukcesie pokazuje komunikat i odświeża stronę."""
    try:
        api_client.request(method, path, json=data)
    except ApiError as error:
        show_api_error(error)
        return
    flash_success(message)
    st.rerun()


tab_clients, tab_interactions = st.tabs(["Klienci", "Interakcje"])

with tab_clients:
    col_status, col_search = st.columns(2)
    status = col_status.selectbox(
        "Status",
        [None, *CLIENT_STATUS_LABELS],
        format_func=lambda s: "Wszystkie" if s is None else CLIENT_STATUS_LABELS[s],
    )
    search = col_search.text_input("Szukaj (firma, osoba, e-mail)").strip().lower()

    shown = [
        c
        for c in clients
        if (status is None or c["status"] == status)
        and search in f"{c['company_name']} {c['contact_person']} {c['contact_email']}".lower()
    ]
    if shown:
        st.dataframe(
            [
                {
                    "ID": c["client_id"],
                    "Firma": c["company_name"],
                    "Osoba kontaktowa": c["contact_person"],
                    "E-mail": c["contact_email"],
                    "Status": label(CLIENT_STATUS_LABELS, c["status"]),
                }
                for c in shown
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Brak klientów.")

    with st.expander("Dodaj klienta"), st.form("add_client", clear_on_submit=True):
        company = st.text_input("Nazwa firmy")
        person = st.text_input("Osoba kontaktowa")
        email = st.text_input("E-mail kontaktowy")
        new_status = st.selectbox(
            "Status", list(CLIENT_STATUS_LABELS), format_func=CLIENT_STATUS_LABELS.get
        )
        if st.form_submit_button("Dodaj", type="primary"):
            save(
                "POST",
                "/clients",
                {
                    "company_name": company,
                    "contact_person": person,
                    "contact_email": email,
                    "status": new_status,
                },
                f"Dodano klienta {company}.",
            )

    if clients:
        with st.expander("Edytuj klienta"):
            client_id = st.selectbox("Klient", list(client_names), format_func=client_names.get)
            client = next(c for c in clients if c["client_id"] == client_id)
            # Klucz formularza zależy od klienta, żeby pola wypełniły się jego danymi.
            with st.form(f"edit_client_{client_id}"):
                edited = {
                    "company_name": st.text_input("Nazwa firmy", client["company_name"]),
                    "contact_person": st.text_input("Osoba kontaktowa", client["contact_person"]),
                    "contact_email": st.text_input("E-mail kontaktowy", client["contact_email"]),
                    "status": st.selectbox(
                        "Status",
                        list(CLIENT_STATUS_LABELS),
                        index=list(CLIENT_STATUS_LABELS).index(client["status"]),
                        format_func=CLIENT_STATUS_LABELS.get,
                    ),
                }
                if st.form_submit_button("Zapisz", type="primary"):
                    changes = {k: v for k, v in edited.items() if v != client[k]}
                    if changes:
                        save("PATCH", f"/clients/{client_id}", changes, "Zapisano zmiany.")
                    else:
                        st.info("Nie zmieniono żadnego pola.")

with tab_interactions:
    col_client, col_type = st.columns(2)
    filter_client = col_client.selectbox(
        "Klient",
        [None, *client_names],
        format_func=lambda c: "Wszyscy" if c is None else client_names[c],
    )
    filter_type = col_type.selectbox(
        "Typ",
        [None, *INTERACTION_TYPE_LABELS],
        format_func=lambda t: "Wszystkie" if t is None else INTERACTION_TYPE_LABELS[t],
    )

    try:
        interactions = api_client.get_all(
            "/client-interactions",
            {"client_id": filter_client, "interaction_type": filter_type},
        )
    except ApiError as error:
        stop_on_api_error(error)

    if interactions:
        st.dataframe(
            [
                {
                    "Data": i["interaction_date"][:16].replace("T", " "),
                    "Typ": label(INTERACTION_TYPE_LABELS, i["interaction_type"]),
                    "Klienci": ", ".join(c["company_name"] for c in i["clients"]),
                    "Uczestnicy": ", ".join(reference.person_name(p) for p in i["participants"]),
                    "Dodał": reference.person_name(i["created_by"]),
                    "Notatka": i["notes"],
                }
                for i in interactions
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Brak interakcji.")

    with st.expander("Dodaj interakcję"), st.form("add_interaction", clear_on_submit=True):
        interaction_type = st.selectbox(
            "Typ", list(INTERACTION_TYPE_LABELS), format_func=INTERACTION_TYPE_LABELS.get
        )
        client_ids = st.multiselect("Klienci", list(client_names), format_func=client_names.get)
        participant_ids = st.multiselect(
            "Uczestnicy", list(employee_names), format_func=employee_names.get
        )
        notes = st.text_area("Notatka")
        if st.form_submit_button("Dodaj", type="primary"):
            if not client_ids:
                st.error("Wybierz co najmniej jednego klienta.")
            else:
                save(
                    "POST",
                    "/client-interactions",
                    {
                        "interaction_type": interaction_type,
                        "notes": notes,
                        "client_ids": client_ids,
                        "participant_employee_ids": participant_ids,
                    },
                    "Dodano interakcję.",
                )
