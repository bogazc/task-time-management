import streamlit as st
from services import api_client
from services.api_client import ApiError, SessionExpiredError, clear_session

DATE_FORMAT = "DD.MM.YYYY"
DATE_COLUMN = st.column_config.DateColumn(format=DATE_FORMAT)
DATETIME_COLUMN = st.column_config.DatetimeColumn(format="DD.MM.YYYY HH:mm")
DATE_COLUMNS = {
    "Data": DATE_COLUMN,
    "Start": DATE_COLUMN,
    "Termin": DATE_COLUMN,
    "Data i godzina": DATETIME_COLUMN,
}

SYSTEM_ROLE_LABELS = {
    "ADMIN": "Administrator",
    "PM": "Kierownik projektu",
    "DEVELOPER": "Programista",
    "ANALYST": "Analityk",
    "TESTER": "Tester",
}

TECHNOLOGY_CATEGORY_LABELS = {
    "BACKEND": "Backend",
    "FRONTEND": "Frontend",
    "DATABASE": "Bazy danych",
    "DEVOPS": "DevOps",
    "TESTING": "Testowanie",
    "COMMUNICATION": "Komunikacja",
}

CLIENT_STATUS_LABELS = {"LEAD": "Lead", "ACTIVE": "Aktywny", "INACTIVE": "Nieaktywny"}

INTERACTION_TYPE_LABELS = {
    "MEETING": "Spotkanie",
    "EMAIL": "E-mail",
    "PHONE": "Rozmowa telefoniczna",
    "CHANGE_REQUEST": "Zgłoszenie zmiany",
}

PROJECT_STATUS_LABELS = {
    "PLANNING": "Planowanie",
    "IN_PROGRESS": "W realizacji",
    "ON_HOLD": "Wstrzymany",
    "COMPLETED": "Zakończony",
}

COMPLEXITY_LABELS = {
    "LOW": "Niska",
    "MEDIUM": "Średnia",
    "HIGH": "Wysoka",
    "ENTERPRISE": "Enterprise",
}

PROJECT_ROLE_LABELS = {
    "TECH_LEAD": "Tech Lead",
    "BACKEND_DEV": "Backend Developer",
    "FRONTEND_DEV": "Frontend Developer",
    "QA_TESTER": "Tester QA",
    "ANALYST": "Analityk",
}

TASK_STATUS_LABELS = {
    "BACKLOG": "Backlog",
    "TODO": "Do zrobienia",
    "IN_PROGRESS": "W toku",
    "REVIEW": "Weryfikacja",
    "DONE": "Zrobione",
}

def label(names, value):
    """Polska nazwa wartości z backendu."""
    if value is None:
        return "–"
    if value in names:
        return names[value]
    return value

def number_or_zero(value):
    """Liczba z API albo 0, gdy pole jest puste."""
    if value is None:
        return 0.0
    return float(value)

def text_or_empty(value):
    """Tekst z API albo pusty napis, gdy pole jest puste (None)."""
    if value is None:
        return ""
    return value

def filter_selectbox(place, title, names, all_text, key=None):
    """Lista wyboru do filtra. Pierwsza opcja (all_text) zwraca None, czyli „bez filtra”.

    place to miejsce na stronie: st albo kolumna z st.columns().
    """
    options = {None: all_text}
    for value in names:
        options[value] = names[value]
    return place.selectbox(title, list(options), format_func=options.get, key=key)

def clickable_table(rows, ids, key):
    """Tabela, w której można kliknąć wiersz. Zwraca ID ostatnio klikniętego wiersza albo None.

    ids to lista ID w tej samej kolejności co rows.
    """
    # ID w kluczu: gdy lista się zmieni, stare kliknięcie nie wskaże innego wiersza.
    table_key = key
    for item_id in ids:
        table_key = table_key + f"_{item_id}"
    table = st.dataframe(
        rows,
        hide_index=True,
        width="stretch",
        column_config=DATE_COLUMNS,
        key=table_key,
        on_select="rerun",
        selection_mode="single-cell",
    )
    selected_key = key + "_selected"
    cells = table["selection"]["cells"]
    if len(cells) > 0:
        row_number = cells[0][0]
        st.session_state[selected_key] = ids[row_number]
    return st.session_state.get(selected_key)

def changed_fields(original, edited):
    """Zwraca tylko pola, których wartość różni się od oryginału (do zapytania PATCH)."""
    changes = {}
    for field in edited:
        if edited[field] != original[field]:
            changes[field] = edited[field]
    return changes

def page_header(title, subtitle):
    st.title(title)
    st.caption(subtitle)

def show_api_error(error):
    """Pokazuje błąd API; przy wygasłej sesji wraca do ekranu logowania."""
    if isinstance(error, SessionExpiredError):
        clear_session(error.message)
        st.rerun()
    st.error(error.message, icon=":material/error:")

def stop_on_api_error(error):
    """Pokazuje błąd API i zatrzymuje dalsze rysowanie strony."""
    show_api_error(error)
    st.stop()

def todo_backend(feature):
    """Krótki znacznik funkcji, która czeka na endpoint w backendzie."""
    st.info(f"{feature}: TODO", icon=":material/construction:")

FLASH_KEY = "ui_flash_message"

def flash_success(message):
    """Zapamiętuje komunikat sukcesu, żeby pokazać go po odświeżeniu strony (st.rerun)."""
    st.session_state[FLASH_KEY] = message

def show_flash():
    """Pokazuje zapamiętany komunikat sukcesu (jeden raz)."""
    if FLASH_KEY in st.session_state:
        message = st.session_state[FLASH_KEY]
        del st.session_state[FLASH_KEY]
        st.success(message, icon=":material/check_circle:")

def save(method, path, data, message):
    """Wysyła dane do API; po sukcesie zapamiętuje komunikat i odświeża stronę."""
    try:
        api_client.request(method, path, json=data)
    except ApiError as error:
        show_api_error(error)
        return
    flash_success(message)
    st.rerun()

def needs_fix(task):
    """True, gdy zadanie zostało odrzucone i wróciło do wykonawcy."""
    return task["status"] == "IN_PROGRESS" and task["reviewed_at"] is not None

def task_status_text(task):
    if needs_fix(task):
        return "W toku (do poprawy)"
    return label(TASK_STATUS_LABELS, task["status"])

def show_review_comment(task):
    if task["review_notes"] is None:
        return
    if needs_fix(task):
        st.warning(f"Do poprawy: {task['review_notes']}")
    else:
        st.write(f"Ostatni komentarz: {task['review_notes']}")

def review_form(task):
    """Sprawdzenie zadania przez ADMIN lub PM: zatwierdzenie albo odrzucenie."""
    path = f"/tasks/{task['task_id']}/review"
    with st.form(f"review_{task['task_id']}"):
        comment = st.text_area("Komentarz (przy odrzuceniu wymagany)")
        with st.container(horizontal=True):
            approved = st.form_submit_button("Zatwierdź", type="primary")
            rejected = st.form_submit_button("Odrzuć")
    if approved:
        message = f"Zatwierdzono zadanie {task['title']}."
        save("POST", path + "/approve", {"comment": comment}, message)
    if rejected:
        if comment.strip() == "":
            st.error("Wpisz w komentarzu, co trzeba poprawić.")
        else:
            message = f"Odrzucono zadanie {task['title']}. Wróciło do wykonawcy."
            save("POST", path + "/reject", {"comment": comment}, message)

@st.dialog("Usuwanie")
def confirm_delete(question, path, message):
    """Okno z pytaniem. Usuwa (DELETE) dopiero po kliknięciu „Tak, usuń”."""
    st.write(question)
    yes_column, no_column = st.columns(2)
    if yes_column.button("Tak, usuń", type="primary", width="stretch"):
        save("DELETE", path, None, message)
    if no_column.button("Anuluj", width="stretch"):
        st.rerun()

def save_changes(path, original, edited, message):
    """Zapisuje (PATCH) tylko zmienione pola; gdy nic się nie zmieniło, mówi o tym."""
    changes = changed_fields(original, edited)
    if len(changes) == 0:
        st.info("Nie zmieniono żadnego pola.")
        return
    save("PATCH", path, changes, message)
