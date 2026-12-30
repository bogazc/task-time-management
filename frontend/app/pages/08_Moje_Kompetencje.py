import streamlit as st
from components.auth_guard import require_login
from components.ui import (
    TECHNOLOGY_CATEGORY_LABELS,
    clickable_table,
    label,
    page_header,
    save,
    show_flash,
    stop_on_api_error,
)
from services import api_client, reference
from services.api_client import ApiError

SKILLS_PATH = "/me/skills"

require_login()
page_header("Moje kompetencje", "Technologie, które znam, i mój poziom")
show_flash()

try:
    my_skills = api_client.get(SKILLS_PATH)
    technologies = reference.technologies()
except ApiError as error:
    stop_on_api_error(error)

def level_field(level):
    return st.number_input(
        "Poziom (1 – podstawowy, 5 – ekspert)", min_value=1, max_value=5, value=level
    )

def save_skill(technology_id, level, message):
    skill = {"technology_id": technology_id, "proficiency_level": level}
    save("PATCH", SKILLS_PATH, {"skills": [skill]}, message)

@st.dialog("Usuwanie")
def confirm_remove(technology_id, name):
    st.write(f"Czy na pewno chcesz usunąć kompetencję {name}?")
    yes_column, no_column = st.columns(2)
    if yes_column.button("Tak, usuń", type="primary", width="stretch"):
        # PUT zapisuje całą listę, więc wysyłamy wszystkie kompetencje oprócz usuwanej.
        remaining = []
        for skill in my_skills:
            if skill["technology_id"] != technology_id:
                remaining.append(
                    {
                        "technology_id": skill["technology_id"],
                        "proficiency_level": skill["proficiency_level"],
                    }
                )
        save("PUT", SKILLS_PATH, {"skills": remaining}, f"Usunięto kompetencję {name}.")
    if no_column.button("Anuluj", width="stretch"):
        st.rerun()

# Lista kompetencji
rows = []
my_ids = []
clicked_id = None
for skill in my_skills:
    technology = skill["technology"]
    my_ids.append(skill["technology_id"])
    rows.append(
        {
            "Technologia": technology["name"],
            "Kategoria": label(TECHNOLOGY_CATEGORY_LABELS, technology["category"]),
            "Poziom (1–5)": skill["proficiency_level"],
        }
    )
if len(rows) == 0:
    st.caption("Nie masz jeszcze żadnych kompetencji.")
else:
    st.caption("Kliknij kompetencję w tabeli, aby zmienić poziom lub ją usunąć.")
    clicked_id = clickable_table(rows, my_ids, "my_skills")

# Dodawanie kompetencji
free_names = {}
for technology in technologies:
    if technology["technology_id"] not in my_ids:
        free_names[technology["technology_id"]] = technology["name"]

with st.expander("Dodaj kompetencję"):
    if len(free_names) == 0:
        st.caption("Masz już wszystkie technologie z katalogu.")
    else:
        with st.form("add_skill", clear_on_submit=True):
            new_id = st.selectbox("Technologia", list(free_names), format_func=free_names.get)
            new_level = level_field(3)
            if st.form_submit_button("Dodaj", type="primary"):
                save_skill(new_id, new_level, f"Dodano kompetencję {free_names[new_id]}.")

# Kliknięta kompetencja
skill = reference.find_by_id(my_skills, "technology_id", clicked_id)
if skill is not None:
    name = skill["technology"]["name"]
    st.subheader(name)
    with st.form(f"edit_skill_{clicked_id}"):
        level = level_field(skill["proficiency_level"])
        if st.form_submit_button("Zapisz", type="primary"):
            if level == skill["proficiency_level"]:
                st.info("Nie zmieniono poziomu.")
            else:
                save_skill(clicked_id, level, f"Zapisano poziom: {name} {level}.")
    if st.button("Usuń kompetencję", key=f"remove_skill_{clicked_id}"):
        confirm_remove(clicked_id, name)
