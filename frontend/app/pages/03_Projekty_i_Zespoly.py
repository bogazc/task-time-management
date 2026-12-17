from datetime import date, timedelta

import streamlit as st

from components.auth_guard import require_login, require_roles
from components.ui import (
    COMPLEXITY_LABELS,
    PROJECT_ROLE_LABELS,
    PROJECT_STATUS_LABELS,
    TECHNOLOGY_CATEGORY_LABELS,
    label,
    page_header,
    save,
    show_flash,
    stop_on_api_error,
    todo_backend,
)
from services import api_client, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

user = require_login()
require_roles(user, (ROLE_ADMIN, ROLE_PM), "Projekty są dostępne dla kadry zarządzającej.")
page_header("Projekty i Zespoły", "Projekty, zespoły projektowe i rekomendowane technologie")
show_flash()

try:
    projects = reference.projects()
    clients = reference.clients()
    employees = reference.active_employees()
    technologies = reference.technologies() or []
except ApiError as error:
    stop_on_api_error(error)

client_names = {c["client_id"]: c["company_name"] for c in clients}
employee_names = {e["employee_id"]: reference.person_name(e) for e in employees}
tech_names = {t["technology_id"]: t["name"] for t in technologies}


def person(employee_id: int) -> str:
    """Imię i nazwisko pracownika; nieaktywnych nie ma na liście, więc pokazujemy ID."""
    return employee_names.get(employee_id, f"Pracownik #{employee_id}")

col_status, col_client = st.columns(2)
filter_status = col_status.selectbox(
    "Status",
    [None, *PROJECT_STATUS_LABELS],
    format_func=lambda s: "Wszystkie" if s is None else PROJECT_STATUS_LABELS[s],
    key="filter_status",
)
filter_client = col_client.selectbox(
    "Klient",
    [None, *client_names],
    format_func=lambda c: "Wszyscy" if c is None else client_names[c],
    key="filter_client",
)
shown = [
    p
    for p in projects
    if (filter_status is None or p["status"] == filter_status)
    and (filter_client is None or p["client_id"] == filter_client)
]
if shown:
    st.dataframe(
        [
            {
                "ID": p["project_id"],
                "Projekt": p["name"],
                "Klient": client_names.get(p["client_id"], "–"),
                "Kierownik": person(p["manager_id"]),
                "Złożoność": label(COMPLEXITY_LABELS, p["complexity_level"]),
                "Status": label(PROJECT_STATUS_LABELS, p["status"]),
                "Start": p["start_date"],
                "Termin": p["deadline"],
                "Estymacja (h)": float(p["estimated_hours"] or 0),
            }
            for p in shown
        ],
        hide_index=True,
        width="stretch",
    )
else:
    st.caption("Brak projektów.")

active_clients = [c["client_id"] for c in clients if c["status"] != "INACTIVE"]
with st.expander("Dodaj projekt"):
    if not active_clients:
        st.caption("Najpierw dodaj aktywnego klienta na stronie Klienci i CRM.")
    else:
        with st.form("add_project", clear_on_submit=True):
            name = st.text_input("Nazwa")
            description = st.text_area("Opis")
            client_id = st.selectbox("Klient", active_clients, format_func=client_names.get)
            managers = list(employee_names)
            manager_id = st.selectbox(
                "Kierownik",
                managers,
                index=managers.index(user.employee_id) if user.employee_id in managers else 0,
                format_func=employee_names.get,
            )
            complexity = st.selectbox(
                "Złożoność", list(COMPLEXITY_LABELS), format_func=COMPLEXITY_LABELS.get
            )
            hours = st.number_input("Estymacja (h)", min_value=0.0, step=10.0)
            start = st.date_input("Data rozpoczęcia", date.today())
            deadline = st.date_input("Termin", date.today() + timedelta(days=30))
            status = st.selectbox(
                "Status", list(PROJECT_STATUS_LABELS), format_func=PROJECT_STATUS_LABELS.get
            )
            if st.form_submit_button("Dodaj", type="primary"):
                save(
                    "POST",
                    "/projects",
                    {
                        "name": name,
                        "description": description,
                        "client_id": client_id,
                        "manager_id": manager_id,
                        "complexity_level": complexity,
                        "estimated_hours": hours,
                        "start_date": start.isoformat(),
                        "deadline": deadline.isoformat(),
                        "status": status,
                    },
                    f"Dodano projekt {name}.",
                )


if not projects:
    st.stop()

st.divider()
project_names = {p["project_id"]: p["name"] for p in projects}
project_id = st.selectbox("Projekt", list(project_names), format_func=project_names.get)
project = next(p for p in projects if p["project_id"] == project_id)

tab_data, tab_team, tab_tech = st.tabs(["Dane projektu", "Zespół", "Technologie"])

with tab_data, st.form(f"edit_project_{project_id}"):
    original = {
        **project,
        "description": project["description"] or "",
        "estimated_hours": float(project["estimated_hours"] or 0),
    }
    statuses = list(PROJECT_STATUS_LABELS)
    complexities = list(COMPLEXITY_LABELS)
    client_ids = list(client_names)
    managers = list(employee_names)
    edited = {
        "name": st.text_input("Nazwa", project["name"]),
        "description": st.text_area("Opis", original["description"]),
        "client_id": st.selectbox(
            "Klient",
            client_ids,
            index=client_ids.index(project["client_id"]),
            format_func=client_names.get,
        ),
        "manager_id": st.selectbox(
            "Kierownik",
            managers,
            index=managers.index(project["manager_id"]) if project["manager_id"] in managers else 0,
            format_func=employee_names.get,
        ),
        "complexity_level": st.selectbox(
            "Złożoność",
            complexities,
            index=complexities.index(project["complexity_level"]),
            format_func=COMPLEXITY_LABELS.get,
        ),
        "estimated_hours": st.number_input(
            "Estymacja (h)", min_value=0.0, step=10.0, value=original["estimated_hours"]
        ),
        "start_date": st.date_input(
            "Data rozpoczęcia", date.fromisoformat(project["start_date"])
        ).isoformat(),
        "deadline": st.date_input("Termin", date.fromisoformat(project["deadline"])).isoformat(),
        "status": st.selectbox(
            "Status",
            statuses,
            index=statuses.index(project["status"]),
            format_func=PROJECT_STATUS_LABELS.get,
        ),
    }
    if st.form_submit_button("Zapisz", type="primary"):
        changes = {k: v for k, v in edited.items() if v != original[k]}
        if changes:
            save("PATCH", f"/projects/{project_id}", changes, "Zapisano zmiany projektu.")
        else:
            st.info("Nie zmieniono żadnego pola.")

with tab_team:
    try:
        members = reference.project_members(project_id)
        allocation = reference.allocation_by_employee(projects)
    except ApiError as error:
        stop_on_api_error(error)

    if members:
        st.dataframe(
            [
                {
                    "Pracownik": reference.person_name(m["employee"]),
                    "Rola w projekcie": label(PROJECT_ROLE_LABELS, m["project_role"]),
                    "Alokacja w projekcie (%)": m["allocation_percentage"],
                    "Łączna alokacja (%)": allocation.get(m["employee_id"], 0),
                }
                for m in members
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Zespół jest pusty.")
    todo_backend("Dobór kompetencji")

    member_ids = [m["employee_id"] for m in members]
    candidates = [e for e in employee_names if e not in member_ids]
    with st.expander("Dodaj do zespołu"):
        if not candidates:
            st.caption("Wszyscy aktywni pracownicy są już w zespole.")
        else:
            with st.form(f"add_member_{project_id}"):
                employee_id = st.selectbox(
                    "Pracownik",
                    candidates,
                    format_func=lambda e: f"{employee_names[e]} (zajęty {allocation.get(e, 0)}%)",
                )
                role = st.selectbox(
                    "Rola w projekcie",
                    list(PROJECT_ROLE_LABELS),
                    format_func=PROJECT_ROLE_LABELS.get,
                )
                percent = st.number_input("Alokacja (%)", min_value=1, max_value=100, value=50)
                if st.form_submit_button("Dodaj", type="primary"):
                    save(
                        "POST",
                        f"/projects/{project_id}/members",
                        {
                            "employee_id": employee_id,
                            "project_role": role,
                            "allocation_percentage": percent,
                        },
                        "Dodano osobę do zespołu.",
                    )

    if members:
        with st.expander("Zmień lub usuń członka zespołu"):
            names = {m["employee_id"]: reference.person_name(m["employee"]) for m in members}
            member_id = st.selectbox("Członek zespołu", list(names), format_func=names.get)
            member = next(m for m in members if m["employee_id"] == member_id)
            roles = list(PROJECT_ROLE_LABELS)
            with st.form(f"edit_member_{project_id}_{member_id}"):
                edited_member = {
                    "project_role": st.selectbox(
                        "Rola w projekcie",
                        roles,
                        index=roles.index(member["project_role"]),
                        format_func=PROJECT_ROLE_LABELS.get,
                    ),
                    "allocation_percentage": st.number_input(
                        "Alokacja (%)",
                        min_value=1,
                        max_value=100,
                        value=member["allocation_percentage"],
                    ),
                }
                if st.form_submit_button("Zapisz", type="primary"):
                    changes = {k: v for k, v in edited_member.items() if v != member[k]}
                    if changes:
                        save(
                            "PATCH",
                            f"/projects/{project_id}/members/{member_id}",
                            changes,
                            "Zapisano zmiany w zespole.",
                        )
                    else:
                        st.info("Nie zmieniono żadnego pola.")
            if st.button("Usuń z zespołu", key=f"remove_member_{project_id}_{member_id}"):
                save(
                    "DELETE",
                    f"/projects/{project_id}/members/{member_id}",
                    None,
                    f"Usunięto {names[member_id]} z zespołu.",
                )

with tab_tech:
    try:
        recommendations = api_client.get(f"/projects/{project_id}/technologies")
    except ApiError as error:
        stop_on_api_error(error)

    if recommendations:
        st.dataframe(
            [
                {
                    "Technologia": r["technology"]["name"],
                    "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, r["technology"]["category"]),
                    "Notatki architekta": r["architect_notes"] or "",
                }
                for r in recommendations
            ],
            hide_index=True,
            width="stretch",
        )
    else:
        st.caption("Brak rekomendowanych technologii.")

    used = [r["technology_id"] for r in recommendations]
    free_tech = [t for t in tech_names if t not in used]
    with st.expander("Dodaj technologię"):
        if not free_tech:
            st.caption("Wszystkie technologie z katalogu są już dodane.")
        else:
            with st.form(f"add_tech_{project_id}"):
                technology_id = st.selectbox(
                    "Technologia",
                    free_tech,
                    format_func=tech_names.get,
                )
                notes = st.text_area("Notatki architekta")
                if st.form_submit_button("Dodaj", type="primary"):
                    save(
                        "POST",
                        f"/projects/{project_id}/technologies",
                        {"technology_id": technology_id, "architect_notes": notes},
                        "Dodano technologię.",
                    )

    if recommendations:
        with st.expander("Zmień lub usuń technologię"):
            rec_names = {r["technology_id"]: r["technology"]["name"] for r in recommendations}
            rec_id = st.selectbox("Rekomendacja", list(rec_names), format_func=rec_names.get)
            rec = next(r for r in recommendations if r["technology_id"] == rec_id)
            with st.form(f"edit_tech_{project_id}_{rec_id}"):
                new_notes = st.text_area("Notatki architekta", rec["architect_notes"] or "")
                if st.form_submit_button("Zapisz", type="primary"):
                    save(
                        "PATCH",
                        f"/projects/{project_id}/technologies/{rec_id}",
                        {"architect_notes": new_notes},
                        "Zapisano notatki.",
                    )
            if st.button("Usuń technologię", key=f"remove_tech_{project_id}_{rec_id}"):
                save(
                    "DELETE",
                    f"/projects/{project_id}/technologies/{rec_id}",
                    None,
                    f"Usunięto {rec_names[rec_id]} z rekomendacji.",
                )
