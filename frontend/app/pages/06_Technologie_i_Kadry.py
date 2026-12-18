import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    SYSTEM_ROLE_LABELS,
    TECHNOLOGY_CATEGORY_LABELS,
    filter_selectbox,
    label,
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

# Role pracowników w backendzie.
ROLES = ["ADMIN", "PM", "DEVELOPER", "ANALYST", "TESTER"]
ROLE_NAMES = {
    "ADMIN": SYSTEM_ROLE_LABELS["ADMIN"],
    "PM": SYSTEM_ROLE_LABELS["PM"],
    "DEVELOPER": SYSTEM_ROLE_LABELS["DEVELOPER"],
    "ANALYST": SYSTEM_ROLE_LABELS["ANALYST"],
    "TESTER": SYSTEM_ROLE_LABELS["TESTER"],
}
ACCOUNT_NAMES = {True: "Aktywne", False: "Nieaktywne"}

user = require_login()
require_roles(
    user, [ROLE_ADMIN, ROLE_PM], "Technologie i kadry są dostępne dla kadry zarządzającej."
)
page_header("Technologie i Kadry", "Pracownicy, ich kompetencje i katalog technologii")
show_flash()

try:
    technologies = reference.technologies()
    # Lista pracowników ze stawkami i kompetencjami jest w API dostępna tylko dla ADMIN.
    if user.is_admin:
        employees = api_client.get_all("/employees")
    else:
        employees = []
except ApiError as error:
    stop_on_api_error(error)

tech_names = reference.names_by_id(technologies, "technology_id", "name")

def skills_text(employee):
    """Kompetencje jako tekst, np. "Python 4, React 3"."""
    parts = []
    for skill in employee["skills"]:
        parts.append(f"{skill['technology']['name']} {skill['proficiency_level']}")
    return ", ".join(parts)

def skill_levels(employee):
    """Słownik {ID technologii: poziom 1–5} z kompetencji pracownika."""
    levels = {}
    for skill in employee["skills"]:
        levels[skill["technology_id"]] = skill["proficiency_level"]
    return levels

tab_people, tab_tech = st.tabs(["Pracownicy", "Technologie"])

# Zakładka: Pracownicy
with tab_people:
    if not user.is_admin:
        st.info("Zarządzanie pracownikami wymaga roli ADMIN.", icon=":material/lock:")
    else:
        # Filtry
        column_role, column_active, column_tech, column_level = st.columns(4)
        filter_role = filter_selectbox(column_role, "Rola", ROLE_NAMES, "Wszystkie")
        filter_active = filter_selectbox(column_active, "Konto", ACCOUNT_NAMES, "Wszystkie")
        filter_tech = filter_selectbox(column_tech, "Technologia", tech_names, "Dowolna")
        min_level = column_level.number_input("Minimalny poziom", min_value=1, max_value=5)
        search = st.text_input("Szukaj (imię, nazwisko, e-mail)").strip().lower()

        rows = []
        for employee in employees:
            if filter_role is not None and employee["system_role"] != filter_role:
                continue
            if filter_active is not None and employee["is_active"] != filter_active:
                continue
            if filter_tech is not None:
                level = skill_levels(employee).get(filter_tech, 0)
                if level < min_level:
                    continue
            text = employee["first_name"] + " " + employee["last_name"] + " " + employee["email"]
            if search not in text.lower():
                continue

            if employee["is_active"]:
                active_text = "Tak"
            else:
                active_text = "Nie"
            rows.append(
                {
                    "ID": employee["employee_id"],
                    "Pracownik": reference.person_name(employee),
                    "E-mail": employee["email"],
                    "Rola": label(SYSTEM_ROLE_LABELS, employee["system_role"]),
                    "Stawka (zł/h)": float(employee["hourly_rate"]),
                    "Aktywny": active_text,
                    "Kompetencje (poziom 1–5)": skills_text(employee),
                }
            )
        if len(rows) == 0:
            st.caption("Brak pracowników.")
        else:
            st.dataframe(rows, hide_index=True, width="stretch")

        # Dodawanie pracownika
        with st.expander("Dodaj pracownika"):
            with st.form("add_employee", clear_on_submit=True):
                first_name = st.text_input("Imię")
                last_name = st.text_input("Nazwisko")
                email = st.text_input("E-mail")
                password = st.text_input("Hasło (12–128 znaków)", type="password")
                role = st.selectbox(
                    "Rola", ROLES, index=ROLES.index("DEVELOPER"), format_func=ROLE_NAMES.get
                )
                rate = st.number_input("Stawka (zł/h)", min_value=0.0, step=10.0)
                st.caption("Kompetencje ustawisz po dodaniu, w sekcji „Edytuj pracownika”.")
                if st.form_submit_button("Dodaj", type="primary"):
                    new_employee = {
                        "first_name": first_name,
                        "last_name": last_name,
                        "email": email,
                        "password": password,
                        "system_role": role,
                        "hourly_rate": rate,
                    }
                    message = f"Dodano pracownika {first_name} {last_name}."
                    save("POST", "/auth/register", new_employee, message)

        # Edycja pracownika
        if len(employees) > 0:
            with st.expander("Edytuj pracownika"):
                employee_labels = {}
                for employee in employees:
                    employee_labels[employee["employee_id"]] = (
                        reference.person_name(employee) + " (" + employee["email"] + ")"
                    )
                employee_id = st.selectbox(
                    "Pracownik", list(employee_labels), format_func=employee_labels.get
                )
                employee = reference.find_by_id(employees, "employee_id", employee_id)
                employee_path = f"/employees/{employee_id}"

                st.markdown("**Dane i rola**")
                with st.form(f"edit_employee_{employee_id}"):
                    first_name = st.text_input(
                        "Imię", employee["first_name"], key=f"first_name_{employee_id}"
                    )
                    last_name = st.text_input(
                        "Nazwisko", employee["last_name"], key=f"last_name_{employee_id}"
                    )
                    email = st.text_input("E-mail", employee["email"], key=f"email_{employee_id}")
                    role = st.selectbox(
                        "Rola",
                        ROLES,
                        index=ROLES.index(employee["system_role"]),
                        format_func=ROLE_NAMES.get,
                        key=f"role_{employee_id}",
                    )
                    rate = st.number_input(
                        "Stawka (zł/h)",
                        min_value=0.0,
                        step=10.0,
                        value=float(employee["hourly_rate"]),
                        key=f"rate_{employee_id}",
                    )
                    if st.form_submit_button("Zapisz", type="primary"):
                        original = employee.copy()
                        original["hourly_rate"] = float(employee["hourly_rate"])
                        edited = {
                            "first_name": first_name,
                            "last_name": last_name,
                            "email": email,
                            "system_role": role,
                            "hourly_rate": rate,
                        }
                        save_changes(employee_path, original, edited, "Zapisano dane pracownika.")

                st.markdown("**Kompetencje** (poziom 1–5)")
                current_levels = skill_levels(employee)
                selected_ids = st.multiselect(
                    "Technologie",
                    list(tech_names),
                    default=list(current_levels),
                    format_func=tech_names.get,
                    key=f"skills_{employee_id}",
                )
                columns = st.columns(3)
                skills = []
                position = 0
                for technology_id in selected_ids:
                    column = columns[position % 3]
                    level = column.number_input(
                        tech_names[technology_id],
                        min_value=1,
                        max_value=5,
                        value=current_levels.get(technology_id, 3),
                        key=f"level_{employee_id}_{technology_id}",
                    )
                    skills.append({"technology_id": technology_id, "proficiency_level": level})
                    position = position + 1
                if st.button("Zapisz kompetencje", key=f"save_skills_{employee_id}"):
                    save(
                        "PUT",
                        employee_path + "/skills",
                        {"skills": skills},
                        "Zapisano kompetencje.",
                    )

                st.markdown("**Konto**")
                status_path = employee_path + "/status"
                if employee["is_active"]:
                    if st.button("Dezaktywuj konto", key=f"deactivate_{employee_id}"):
                        message = "Konto zostało dezaktywowane."
                        save("PATCH", status_path, {"is_active": False}, message)
                else:
                    if st.button("Aktywuj konto", key=f"activate_{employee_id}"):
                        message = "Konto zostało aktywowane."
                        save("PATCH", status_path, {"is_active": True}, message)

# Zakładka: Technologie
with tab_tech:
    category = filter_selectbox(st, "Kategoria", TECHNOLOGY_CATEGORY_LABELS, "Wszystkie")
    rows = []
    for technology in technologies:
        if category is not None and technology["category"] != category:
            continue
        rows.append(
            {
                "Technologia": technology["name"],
                "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, technology["category"]),
                "Wytyczne": text_or_empty(technology["recommendation_guidelines"]),
            }
        )
    st.dataframe(rows, hide_index=True, width="stretch")
    todo_backend("Edycja katalogu")
