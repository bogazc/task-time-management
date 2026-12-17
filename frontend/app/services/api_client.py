import contextlib
import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
TIMEOUT = httpx.Timeout(8.0, connect=3.0)
MAX_PAGE_SIZE = 100

ACCESS_TOKEN_KEY = "auth_access_token"
REFRESH_TOKEN_KEY = "auth_refresh_token"
FLASH_KEY = "auth_flash_message"

_DETAIL_TRANSLATIONS = {
    "Invalid or expired credentials": "Nieprawidłowe lub wygasłe dane logowania.",
    "Administrator privileges are required": "Ta operacja wymaga roli ADMIN.",
    "Administrator or project manager privileges are required": (
        "Ta operacja wymaga roli ADMIN lub PM."
    ),
    "Employee not found": "Nie znaleziono pracownika.",
    "At least one employee field must be provided": "Nie zmieniono żadnego pola.",
    "Employee fields cannot be null": "Pola pracownika nie mogą być puste.",
    "One or more technology IDs do not exist": "Wybrana technologia nie istnieje.",
    "The last active administrator cannot be demoted": (
        "Nie można odebrać roli ostatniemu aktywnemu administratorowi."
    ),
    "The employee skills could not be updated": "Nie udało się zapisać kompetencji.",
    "An employee with this email already exists or the data violates a database constraint": (
        "Pracownik z tym adresem e-mail już istnieje albo dane naruszają ograniczenia bazy."
    ),
    "Client not found": "Nie znaleziono klienta.",
    "At least one client field must be provided": "Nie zmieniono żadnego pola.",
    "Client fields cannot be null": "Pola klienta nie mogą być puste.",
    "One or more client IDs do not exist": "Wybrany klient nie istnieje.",
    "One or more participant employee IDs do not exist or are inactive": (
        "Wybrany uczestnik nie istnieje albo jest nieaktywny."
    ),
    "Project not found": "Nie znaleziono projektu.",
    "At least one project field must be provided": "Nie zmieniono żadnego pola.",
    "Client ID does not exist": "Wybrany klient nie istnieje.",
    "Projects cannot be created for inactive clients": (
        "Nie można utworzyć projektu dla nieaktywnego klienta."
    ),
    "Projects cannot be assigned to inactive clients": (
        "Nie można przypisać projektu do nieaktywnego klienta."
    ),
    "Project manager must be an active administrator or project manager": (
        "Kierownikiem projektu może być tylko aktywny ADMIN lub PM."
    ),
    "Project start date must not be after its deadline": (
        "Data rozpoczęcia nie może być późniejsza niż termin."
    ),
    "Deadline cannot be in the past": "Termin nie może być w przeszłości.",
    "Employee ID does not exist or the employee is inactive": (
        "Pracownik nie istnieje albo jest nieaktywny."
    ),
    "Employee is already assigned to this project": "Pracownik jest już w zespole projektu.",
    "Adding this project allocation would exceed the employee's 100% allocation limit": (
        "Przekroczony limit 100% alokacji pracownika."
    ),
    "Updating this project allocation would exceed the employee's 100% allocation limit": (
        "Przekroczony limit 100% alokacji pracownika."
    ),
    "Project member not found": "Nie znaleziono członka zespołu.",
    "Project members assigned to unfinished tasks cannot be removed": (
        "Nie można usunąć osoby przypisanej do niezakończonych zadań."
    ),
    "Technology ID does not exist": "Wybrana technologia nie istnieje.",
    "Technology is already recommended for this project": (
        "Ta technologia jest już w rekomendacjach projektu."
    ),
    "Project technology recommendation not found": "Nie znaleziono rekomendacji technologii.",
    "Password must contain between 12 and 128 characters": "Hasło musi mieć od 12 do 128 znaków.",
    "Name must not be empty": "Pole nie może być puste.",
    "Each technology can only be assigned once": "Każdą technologię można przypisać raz.",
    "An administrator cannot deactivate their own account": (
        "Nie możesz dezaktywować własnego konta."
    ),
    "The last active administrator cannot be deactivated": (
        "Nie można dezaktywować ostatniego aktywnego administratora."
    ),
}

_FIELD_LABELS = {
    "email": "E-mail",
    "password": "Hasło",
    "first_name": "Imię",
    "last_name": "Nazwisko",
    "system_role": "Rola",
    "hourly_rate": "Stawka godzinowa",
    "skills": "Kompetencje",
    "proficiency_level": "Poziom",
    "technology_id": "Technologia",
    "is_active": "Status",
    "company_name": "Nazwa firmy",
    "contact_person": "Osoba kontaktowa",
    "contact_email": "E-mail kontaktowy",
    "status": "Status",
    "interaction_type": "Typ",
    "notes": "Notatka",
    "client_ids": "Klienci",
    "participant_employee_ids": "Uczestnicy",
    "name": "Nazwa",
    "description": "Opis",
    "client_id": "Klient",
    "manager_id": "Kierownik",
    "complexity_level": "Złożoność",
    "estimated_hours": "Estymacja (h)",
    "start_date": "Data rozpoczęcia",
    "deadline": "Termin",
    "employee_id": "Pracownik",
    "project_role": "Rola w projekcie",
    "allocation_percentage": "Alokacja (%)",
    "architect_notes": "Notatki architekta",
}


class ApiError(Exception):
    """Błąd komunikacji z API z komunikatem gotowym do pokazania użytkownikowi."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.message = message

    @property
    def is_forbidden(self) -> bool:
        return self.status_code == 403


class SessionExpiredError(ApiError):
    """Nie udało się odświeżyć sesji; użytkownik musi zalogować się ponownie."""


def _format_validation_errors(detail: list[Any]) -> str:
    messages = []
    for item in detail:
        if not isinstance(item, dict):
            continue
        location = [str(part) for part in item.get("loc", []) if part not in ("body", "query")]
        field = _FIELD_LABELS.get(location[-1], location[-1]) if location else ""
        message = str(item.get("msg", "niepoprawna wartość")).removeprefix("Value error, ")
        message = _DETAIL_TRANSLATIONS.get(message, message)
        messages.append(f"{field}: {message}" if field else message)
    return "Niepoprawne dane: " + "; ".join(messages) if messages else "Niepoprawne dane."


def _error_message(response: httpx.Response) -> str:
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None

    if isinstance(detail, list):
        return _format_validation_errors(detail)
    if isinstance(detail, str):
        return _DETAIL_TRANSLATIONS.get(detail, detail)
    if response.status_code == 403:
        return "Brak uprawnień do tej operacji."
    if response.status_code == 404:
        return "Nie znaleziono zasobu."
    if response.status_code >= 500:
        return (
            f"Błąd serwera (HTTP {response.status_code}). "
            "Operacja mogła zostać wykonana, odśwież dane przed ponowną próbą."
        )
    return f"Nieoczekiwana odpowiedź serwera (HTTP {response.status_code})."


def _send(method: str, path: str, **kwargs: Any) -> httpx.Response:
    try:
        return httpx.request(method, f"{API_URL}{path}", timeout=TIMEOUT, **kwargs)
    except httpx.RequestError as error:
        raise ApiError(0, f"Brak połączenia z backendem ({API_URL}).") from error


def store_tokens(tokens: dict[str, Any]) -> None:
    st.session_state[ACCESS_TOKEN_KEY] = tokens["access_token"]
    st.session_state[REFRESH_TOKEN_KEY] = tokens["refresh_token"]


def clear_session(flash_message: str | None = None) -> None:
    st.session_state.clear()
    if flash_message:
        st.session_state[FLASH_KEY] = flash_message


def _refresh_tokens() -> bool:
    refresh_token = st.session_state.get(REFRESH_TOKEN_KEY)
    if not refresh_token:
        return False
    response = _send("POST", "/auth/refresh", json={"refresh_token": refresh_token})
    if response.status_code != 200:
        return False
    store_tokens(response.json())
    return True


def login(email: str, password: str) -> None:
    """Loguje użytkownika (POST /auth/login) i zapisuje tokeny w sesji."""
    response = _send("POST", "/auth/login", json={"email": email, "password": password})
    if response.status_code == 401:
        raise ApiError(401, "Nieprawidłowy e-mail lub hasło.")
    if response.status_code != 200:
        raise ApiError(response.status_code, _error_message(response))
    store_tokens(response.json())


def logout() -> None:
    """Unieważnia refresh token w backendzie (POST /auth/logout) i czyści sesję."""
    refresh_token = st.session_state.get(REFRESH_TOKEN_KEY)
    if refresh_token:
        with contextlib.suppress(ApiError):
            _send("POST", "/auth/logout", json={"refresh_token": refresh_token})
    clear_session()


def request(
    method: str,
    path: str,
    *,
    json: Any = None,
    params: Any = None,
) -> Any:
    """Wysyła uwierzytelnione żądanie i zwraca zdekodowany JSON (``None`` dla 204)."""

    def send() -> httpx.Response:
        headers = {}
        token = st.session_state.get(ACCESS_TOKEN_KEY)
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return _send(method, path, json=json, params=params, headers=headers)

    response = send()
    if response.status_code == 401:
        if not _refresh_tokens():
            raise SessionExpiredError(401, "Sesja wygasła. Zaloguj się ponownie.")
        response = send()
        if response.status_code == 401:
            raise SessionExpiredError(401, "Sesja wygasła. Zaloguj się ponownie.")

    if response.is_error:
        raise ApiError(response.status_code, _error_message(response))
    if response.status_code == 204 or not response.content:
        return None
    return response.json()


def get(path: str, params: Any = None) -> Any:
    return request("GET", path, params=params)


def get_page(path: str, params: dict[str, Any] | None, limit: int, offset: int) -> list[Any]:
    query = _to_query(params)
    query += [("limit", limit), ("offset", offset)]
    return request("GET", path, params=query)


def get_all(path: str, params: dict[str, Any] | None = None, max_pages: int = 50) -> list[Any]:
    """Pobiera wszystkie strony listy paginowanej (``limit``/``offset``)."""
    items: list[Any] = []
    for page in range(max_pages):
        batch = get_page(path, params, MAX_PAGE_SIZE, page * MAX_PAGE_SIZE)
        items.extend(batch)
        if len(batch) < MAX_PAGE_SIZE:
            break
    return items


def _to_query(params: dict[str, Any] | None) -> list[tuple[str, Any]]:
    """Zamienia słownik na listę par; listy dają powtórzone parametry (np. technology_ids)."""
    query: list[tuple[str, Any]] = []
    for key, value in (params or {}).items():
        if value is None or value == "" or value == []:
            continue
        if isinstance(value, list | tuple | set):
            query.extend((key, item) for item in value)
        elif isinstance(value, bool):
            query.append((key, "true" if value else "false"))
        else:
            query.append((key, value))
    return query
