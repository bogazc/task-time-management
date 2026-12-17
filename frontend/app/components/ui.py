from typing import NoReturn

import streamlit as st

from services import api_client
from services.api_client import ApiError, SessionExpiredError, clear_session

SYSTEM_ROLE_LABELS = {
    "ADMIN": "Administrator",
    "PM": "Kierownik projektu",
    "DEVELOPER": "Programista",
    "ANALYST": "Analityk",
    "TESTER": "Tester",
    "EXECUTOR": "Wykonawca (DEV / AN / QA)",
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


def label(mapping: dict[str, str], value: str | None, empty: str = "–") -> str:
    if value is None:
        return empty
    return mapping.get(value, value)


def page_header(title: str, subtitle: str) -> None:
    st.title(title)
    st.caption(subtitle)


def show_api_error(error: ApiError) -> None:
    """Pokazuje błąd API; przy wygasłej sesji wraca do ekranu logowania."""
    if isinstance(error, SessionExpiredError):
        clear_session(error.message)
        st.rerun()
    st.error(error.message, icon=":material/error:")


def stop_on_api_error(error: ApiError) -> NoReturn:
    show_api_error(error)
    st.stop()


def todo_backend(feature: str) -> None:
    """Krótki znacznik funkcji, która czeka na endpoint w backendzie, np. "Czas pracy: TODO"."""
    st.info(f"{feature}: TODO", icon=":material/construction:")


_FLASH_KEY = "ui_flash_message"


def flash_success(message: str) -> None:
    """Zapamiętuje komunikat sukcesu do pokazania po ``st.rerun()``."""
    st.session_state[_FLASH_KEY] = message


def show_flash() -> None:
    message = st.session_state.pop(_FLASH_KEY, None)
    if message:
        st.success(message, icon=":material/check_circle:")


def save(method: str, path: str, data: dict | None, message: str) -> None:
    """Wysyła dane do API; po sukcesie pokazuje komunikat i odświeża stronę."""
    try:
        api_client.request(method, path, json=data)
    except ApiError as error:
        show_api_error(error)
        return
    flash_success(message)
    st.rerun()
