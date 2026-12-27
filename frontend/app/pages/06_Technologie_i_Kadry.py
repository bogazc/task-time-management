import streamlit as st
from components.auth_guard import require_login, require_roles
from components.ui import (
    SYSTEM_ROLE_LABELS,
    TECHNOLOGY_CATEGORY_LABELS,
    clickable_table,
    filter_selectbox,
    label,
    page_header,
    save,
    save_changes,
    show_flash,
    stop_on_api_error,
    text_or_empty,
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

def technology_fields(technology):
    """Pola formularza technologii; te same przy dodawaniu i edycji."""
    categories = list(TECHNOLOGY_CATEGORY_LABELS)
    column1, column2 = st.columns(2)
    name = column1.text_input("Nazwa", technology["name"])
    category = column2.selectbox(
        "Kategoria",
        categories,
        index=categories.index(technology["category"]),
        format_func=TECHNOLOGY_CATEGORY_LABELS.get,
    )
    guidelines = st.text_area("Wytyczne", technology["recommendation_guidelines"])
    return {"name": name, "category": category, "recommendation_guidelines": guidelines}

# key i on_change: po zapisie zostaje otwarta ta sama zakładka
tab_people, tab_tech = st.tabs(["Pracownicy", "Technologie"], key="people_tabs", on_change="rerun")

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
        shown_ids = []
        employee_id = None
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
            shown_ids.append(employee["employee_id"])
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
            st.caption("Kliknij pracownika w tabeli, aby zmienić jego dane, kompetencje lub konto.")
            employee_id = clickable_table(rows, shown_ids, "employees")

        # Dodawanie pracownika
        with st.expander("Dodaj pracownika"):
            with st.form("add_employee", clear_on_submit=True):
                column1, column2 = st.columns(2)
                first_name = column1.text_input("Imię")
                last_name = column2.text_input("Nazwisko")
                email = column1.text_input("E-mail")
                password = column2.text_input("Hasło (12–128 znaków)", type="password")
                role = column1.selectbox(
                    "Rola", ROLES, index=ROLES.index("DEVELOPER"), format_func=ROLE_NAMES.get
                )
                rate = column2.number_input("Stawka (zł/h)", min_value=0.0, step=10.0)
                st.caption("Kompetencje ustawisz po dodaniu, gdy klikniesz pracownika w tabeli.")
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

        # Edycja klikniętego pracownika
        employee = reference.find_by_id(employees, "employee_id", employee_id)
        if employee is not None:
            st.subheader(reference.person_name(employee))
            employee_path = f"/employees/{employee_id}"

            st.markdown("**Dane i rola**")
            with st.form(f"edit_employee_{employee_id}"):
                column1, column2 = st.columns(2)
                first_name = column1.text_input(
                    "Imię", employee["first_name"], key=f"first_name_{employee_id}"
                )
                last_name = column2.text_input(
                    "Nazwisko", employee["last_name"], key=f"last_name_{employee_id}"
                )
                email = st.text_input("E-mail", employee["email"], key=f"email_{employee_id}")
                column3, column4 = st.columns(2)
                role = column3.selectbox(
                    "Rola",
                    ROLES,
                    index=ROLES.index(employee["system_role"]),
                    format_func=ROLE_NAMES.get,
                    key=f"role_{employee_id}",
                )
                rate = column4.number_input(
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
                placeholder="Wybierz technologie",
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
    shown_ids = []
    technology_id = None
    for technology in technologies:
        if category is not None and technology["category"] != category:
            continue
        shown_ids.append(technology["technology_id"])
        rows.append(
            {
                "Technologia": technology["name"],
                "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, technology["category"]),
                "Wytyczne": text_or_empty(technology["recommendation_guidelines"]),
            }
        )
    if len(rows) == 0:
        st.caption("Brak technologii.")
    elif not user.is_admin:
        st.dataframe(rows, hide_index=True, width="stretch")
    else:
        st.caption("Kliknij technologię w tabeli, aby ją edytować.")
        technology_id = clickable_table(rows, shown_ids, "technologies")

    # Dodawanie i edycja (tylko ADMIN)
    if user.is_admin:
        with st.expander("Dodaj technologię"):
            empty_technology = {
                "name": "",
                "category": "BACKEND",
                "recommendation_guidelines": "",
            }
            with st.form("add_technology", clear_on_submit=True):
                new_technology = technology_fields(empty_technology)
                if st.form_submit_button("Dodaj", type="primary"):
                    message = f"Dodano technologię {new_technology['name']}."
                    save("POST", "/technologies", new_technology, message)

        technology = reference.find_by_id(technologies, "technology_id", technology_id)
        if technology is not None:
            st.subheader(technology["name"])
            original = technology.copy()
            original["recommendation_guidelines"] = text_or_empty(
                technology["recommendation_guidelines"]
            )
            with st.form(f"edit_technology_{technology_id}"):
                edited = technology_fields(original)
                if st.form_submit_button("Zapisz", type="primary"):
                    path = f"/technologies/{technology_id}"
                    save_changes(path, original, edited, "Zapisano technologię.")
