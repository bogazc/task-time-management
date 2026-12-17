import streamlit as st

from components.auth_guard import require_login, require_roles
from components.ui import (
    SYSTEM_ROLE_LABELS,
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

ROLES = ["ADMIN", "PM", "DEVELOPER", "ANALYST", "TESTER"]

user = require_login()
require_roles(
    user, (ROLE_ADMIN, ROLE_PM), "Technologie i kadry są dostępne dla kadry zarządzającej."
)
page_header("Technologie i Kadry", "Pracownicy, ich kompetencje i katalog technologii")
show_flash()

try:
    technologies = reference.technologies() or []
    employees = api_client.get_all("/employees") if user.is_admin else []
except ApiError as error:
    stop_on_api_error(error)

tech_names = {t["technology_id"]: t["name"] for t in technologies}


def skills_text(employee: dict) -> str:
    """Kompetencje jako tekst, np. "Python 4, React 3"."""
    return ", ".join(
        f"{s['technology']['name']} {s['proficiency_level']}" for s in employee["skills"]
    )


tab_people, tab_tech = st.tabs(["Pracownicy", "Technologie"])

with tab_people:
    if not user.is_admin:
        st.info("Zarządzanie pracownikami wymaga roli ADMIN.", icon=":material/lock:")
    else:
        col_role, col_active, col_tech, col_level = st.columns(4)
        filter_role = col_role.selectbox(
            "Rola",
            [None, *ROLES],
            format_func=lambda r: "Wszystkie" if r is None else SYSTEM_ROLE_LABELS[r],
        )
        filter_active = col_active.selectbox(
            "Konto",
            [None, True, False],
            format_func=lambda a: {None: "Wszystkie", True: "Aktywne", False: "Nieaktywne"}[a],
        )
        filter_tech = col_tech.selectbox(
            "Technologia",
            [None, *tech_names],
            format_func=lambda t: "Dowolna" if t is None else tech_names[t],
        )
        min_level = col_level.number_input("Minimalny poziom", min_value=1, max_value=5)
        search = st.text_input("Szukaj (imię, nazwisko, e-mail)").strip().lower()

        def matches(e: dict) -> bool:
            levels = {s["technology_id"]: s["proficiency_level"] for s in e["skills"]}
            text = f"{e['first_name']} {e['last_name']} {e['email']}".lower()
            return (
                (filter_role is None or e["system_role"] == filter_role)
                and (filter_active is None or e["is_active"] == filter_active)
                and (filter_tech is None or levels.get(filter_tech, 0) >= min_level)
                and search in text
            )

        shown = [e for e in employees if matches(e)]
        if shown:
            st.dataframe(
                [
                    {
                        "ID": e["employee_id"],
                        "Pracownik": reference.person_name(e),
                        "E-mail": e["email"],
                        "Rola": label(SYSTEM_ROLE_LABELS, e["system_role"]),
                        "Stawka (zł/h)": float(e["hourly_rate"]),
                        "Aktywny": "Tak" if e["is_active"] else "Nie",
                        "Kompetencje (poziom 1–5)": skills_text(e),
                    }
                    for e in shown
                ],
                hide_index=True,
                width="stretch",
            )
        else:
            st.caption("Brak pracowników.")

        with st.expander("Dodaj pracownika"), st.form("add_employee", clear_on_submit=True):
            first_name = st.text_input("Imię")
            last_name = st.text_input("Nazwisko")
            email = st.text_input("E-mail")
            password = st.text_input("Hasło (12–128 znaków)", type="password")
            role = st.selectbox("Rola", ROLES, index=2, format_func=SYSTEM_ROLE_LABELS.get)
            rate = st.number_input("Stawka (zł/h)", min_value=0.0, step=10.0)
            st.caption("Kompetencje ustawisz po dodaniu, w sekcji „Edytuj pracownika”.")
            if st.form_submit_button("Dodaj", type="primary"):
                save(
                    "POST",
                    "/auth/register",
                    {
                        "first_name": first_name,
                        "last_name": last_name,
                        "email": email,
                        "password": password,
                        "system_role": role,
                        "hourly_rate": rate,
                    },
                    f"Dodano pracownika {first_name} {last_name}.",
                )

        if employees:
            with st.expander("Edytuj pracownika"):
                names = {
                    e["employee_id"]: f"{reference.person_name(e)} ({e['email']})"
                    for e in employees
                }
                employee_id = st.selectbox("Pracownik", list(names), format_func=names.get)
                employee = next(e for e in employees if e["employee_id"] == employee_id)

                st.markdown("**Dane i rola**")
                with st.form(f"edit_employee_{employee_id}"):
                    edited = {
                        "first_name": st.text_input(
                            "Imię", employee["first_name"], key=f"fn_{employee_id}"
                        ),
                        "last_name": st.text_input(
                            "Nazwisko", employee["last_name"], key=f"ln_{employee_id}"
                        ),
                        "email": st.text_input(
                            "E-mail", employee["email"], key=f"em_{employee_id}"
                        ),
                        "system_role": st.selectbox(
                            "Rola",
                            ROLES,
                            index=ROLES.index(employee["system_role"]),
                            format_func=SYSTEM_ROLE_LABELS.get,
                            key=f"role_{employee_id}",
                        ),
                        "hourly_rate": st.number_input(
                            "Stawka (zł/h)",
                            min_value=0.0,
                            step=10.0,
                            value=float(employee["hourly_rate"]),
                            key=f"rate_{employee_id}",
                        ),
                    }
                    if st.form_submit_button("Zapisz", type="primary"):
                        original = {**employee, "hourly_rate": float(employee["hourly_rate"])}
                        changes = {k: v for k, v in edited.items() if v != original[k]}
                        if changes:
                            save(
                                "PATCH",
                                f"/employees/{employee_id}",
                                changes,
                                "Zapisano dane pracownika.",
                            )
                        else:
                            st.info("Nie zmieniono żadnego pola.")

                st.markdown("**Kompetencje** (poziom 1–5)")
                current = {s["technology_id"]: s["proficiency_level"] for s in employee["skills"]}
                selected = st.multiselect(
                    "Technologie",
                    list(tech_names),
                    default=list(current),
                    format_func=tech_names.get,
                    key=f"skills_{employee_id}",
                )
                columns = st.columns(3)
                levels = {
                    tech_id: columns[i % 3].number_input(
                        tech_names[tech_id],
                        min_value=1,
                        max_value=5,
                        value=current.get(tech_id, 3),
                        key=f"level_{employee_id}_{tech_id}",
                    )
                    for i, tech_id in enumerate(selected)
                }
                if st.button("Zapisz kompetencje", key=f"save_skills_{employee_id}"):
                    save(
                        "PUT",
                        f"/employees/{employee_id}/skills",
                        {
                            "skills": [
                                {"technology_id": t, "proficiency_level": level}
                                for t, level in levels.items()
                            ]
                        },
                        "Zapisano kompetencje.",
                    )

                st.markdown("**Konto**")
                if employee["is_active"]:
                    if st.button("Dezaktywuj konto", key=f"deactivate_{employee_id}"):
                        save(
                            "PATCH",
                            f"/employees/{employee_id}/status",
                            {"is_active": False},
                            "Konto zostało dezaktywowane.",
                        )
                elif st.button("Aktywuj konto", key=f"activate_{employee_id}"):
                    save(
                        "PATCH",
                        f"/employees/{employee_id}/status",
                        {"is_active": True},
                        "Konto zostało aktywowane.",
                    )

with tab_tech:
    category = st.selectbox(
        "Kategoria",
        [None, *TECHNOLOGY_CATEGORY_LABELS],
        format_func=lambda c: "Wszystkie" if c is None else TECHNOLOGY_CATEGORY_LABELS[c],
    )
    st.dataframe(
        [
            {
                "Technologia": t["name"],
                "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, t["category"]),
                "Wytyczne": t["recommendation_guidelines"] or "",
            }
            for t in technologies
            if category is None or t["category"] == category
        ],
        hide_index=True,
        width="stretch",
    )
    todo_backend("Edycja katalogu")
