import os
import httpx
import streamlit as st

API_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")
TIMEOUT = httpx.Timeout(8.0, connect=3.0)
PAGE_SIZE = 100

ACCESS_TOKEN_KEY = "auth_access_token"
REFRESH_TOKEN_KEY = "auth_refresh_token"
FLASH_KEY = "auth_flash_message"

DETAIL_TRANSLATIONS = {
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
    "Technology not found": "Nie znaleziono technologii.",
    "Technology name must not be empty": "Pole nie może być puste.",
    "A technology with this name already exists": "Technologia o tej nazwie już istnieje.",
    "Password must contain between 12 and 128 characters": "Hasło musi mieć od 12 do 128 znaków.",
    "Name must not be empty": "Pole nie może być puste.",
    "Each technology can only be assigned once": "Każdą technologię można przypisać raz.",
    "An administrator cannot deactivate their own account": (
        "Nie możesz dezaktywować własnego konta."
    ),
    "The last active administrator cannot be deactivated": (
        "Nie można dezaktywować ostatniego aktywnego administratora."
    ),
    "String should have at least 1 character": "Pole nie może być puste.",
    "Task title must not be empty": "Pole nie może być puste.",
    "Task not found": "Nie znaleziono zadania.",
    "Parent task not found": "Nie znaleziono zadania głównego.",
    "Task start date must not be after its deadline": (
        "Data rozpoczęcia nie może być późniejsza niż termin."
    ),
    "Task cannot start before its project": "Zadanie nie może zacząć się przed projektem.",
    "Task deadline cannot be after its project deadline": (
        "Termin zadania nie może być późniejszy niż termin projektu."
    ),
    "All assigned employees must be active members of the project": (
        "Wykonawcą może być tylko aktywny członek zespołu projektu."
    ),
    "Task dates cannot exclude existing subtasks": (
        "Daty zadania muszą obejmować wszystkie jego podzadania."
    ),
    "Task estimate cannot be lower than the sum of its direct subtasks": (
        "Estymacja zadania nie może być mniejsza niż suma jego podzadań."
    ),
    "Task cannot be completed while it has unfinished subtasks": (
        "Nie można zakończyć zadania, które ma niezakończone podzadania."
    ),
    "Tasks with logged work cannot be deleted": (
        "Nie można usunąć zadania z zapisanym czasem pracy."
    ),
    "Tasks with subtasks cannot be deleted": "Nie można usunąć zadania, które ma podzadania.",
    "Subtasks cannot have their own subtasks": "Podzadanie nie może mieć własnych podzadań.",
    "A task cannot have more than 10 subtasks": "Zadanie może mieć najwyżej 10 podzadań.",
    "Subtask dates must be within its parent task dates": (
        "Daty podzadania muszą mieścić się w datach zadania głównego."
    ),
    "Subtask estimate cannot exceed its parent task estimate": (
        "Estymacja podzadania nie może być większa niż estymacja zadania głównego."
    ),
    "Direct subtask estimates cannot exceed the parent task estimate": (
        "Suma godzin podzadań nie może być większa niż estymacja zadania głównego."
    ),
    "A completed parent task cannot have an unfinished subtask": (
        "Zakończone zadanie nie może mieć niezakończonych podzadań."
    ),
    "Required technology does not exist": "Wybrana technologia nie istnieje.",
    "Tasks in review or completed cannot be claimed": (
        "Nie można pobrać zadania, które jest sprawdzane albo zakończone."
    ),
    "Only tasks in review can be approved": "To zadanie nie czeka już na sprawdzenie.",
    "Only tasks in review can be rejected": "To zadanie nie czeka już na sprawdzenie.",
    "Work date cannot be in the future": "Data pracy nie może być w przyszłości.",
    "Task has already been assigned": "Ktoś już pobrał to zadanie.",
    "You must be an active member of the task's project to claim it": (
        "Zadanie może pobrać tylko członek zespołu projektu."
    ),
    "You can only update tasks assigned to you": "To zadanie nie jest już przypisane do Ciebie.",
    "You can only log time for tasks assigned to you": (
        "Czas można wpisać tylko do zadania przypisanego do Ciebie."
    ),
    "You can only update your own time logs": "Możesz poprawiać tylko swoje wpisy.",
    "You can only delete your own time logs": "Możesz usuwać tylko swoje wpisy.",
    "Report start date must not be after its end": (
        "Data początkowa nie może być późniejsza niż końcowa."
    ),
    "Time log not found": "Nie znaleziono wpisu czasu pracy.",
    "Work description must not be empty": "Pole nie może być puste.",
}

# Nazwy pól używane w komunikatach o błędach walidacji.
FIELD_LABELS = {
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
    "category": "Kategoria",
    "recommendation_guidelines": "Wytyczne",
    "title": "Tytuł",
    "comment": "Komentarz",
    "employee_ids": "Wykonawcy",
    "required_technology_id": "Wymagana technologia",
    "task_id": "Zadanie",
    "work_date": "Data pracy",
    "hours_spent": "Godziny",
    "work_description": "Opis pracy",
}

class ApiError(Exception):
    """Błąd komunikacji z API z komunikatem gotowym do pokazania użytkownikowi."""

    def __init__(self, status_code, message):
        super().__init__(message)
        self.status_code = status_code
        self.message = message

class SessionExpiredError(ApiError):
    """Nie udało się odświeżyć sesji – użytkownik musi zalogować się ponownie."""

def translate(message):
    if message in DETAIL_TRANSLATIONS:
        return DETAIL_TRANSLATIONS[message]
    if message.startswith("Task status cannot transition"):
        return "Status zadania można zmienić tylko o jeden krok do przodu."
    if message.startswith("Time cannot be logged for tasks in"):
        return "Do zadania z backlogu albo zakończonego nie można wpisać godzin."
    if message.startswith("Activating this project would exceed"):
        return "Nie można wznowić projektu: ktoś z zespołu miałby ponad 100% alokacji."
    return message

def format_validation_errors(errors):
    messages = []
    for error in errors:
        field = ""
        location = error.get("loc", [])
        if len(location) > 0:
            field_name = str(location[-1])
            if field_name not in ("body", "query"):
                field = FIELD_LABELS.get(field_name, field_name)

        message = str(error.get("msg", "niepoprawna wartość"))
        message = message.replace("Value error, ", "")
        message = translate(message)

        if field:
            messages.append(field + ": " + message)
        else:
            messages.append(message)

    if len(messages) == 0:
        return "Niepoprawne dane."
    return "Niepoprawne dane: " + "; ".join(messages)

def error_message(response):
    """Zamienia odpowiedź z błędem na tekst dla użytkownika."""
    try:
        detail = response.json().get("detail")
    except (ValueError, AttributeError):
        detail = None

    if isinstance(detail, list):
        return format_validation_errors(detail)
    if isinstance(detail, str):
        return translate(detail)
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

def send(method, path, json=None, params=None, headers=None):
    """Wysyła zapytanie HTTP do backendu. Brak połączenia zamienia na ApiError."""
    try:
        return httpx.request(
            method,
            API_URL + path,
            json=json,
            params=params,
            headers=headers,
            timeout=TIMEOUT,
        )
    except httpx.RequestError as error:
        raise ApiError(0, f"Brak połączenia z backendem ({API_URL}).") from error

def store_tokens(tokens):
    st.session_state[ACCESS_TOKEN_KEY] = tokens["access_token"]
    st.session_state[REFRESH_TOKEN_KEY] = tokens["refresh_token"]

def clear_session(flash_message=None):
    """Usuwa wszystko z sesji (wylogowanie). Komunikat pokaże się na ekranie logowania."""
    st.session_state.clear()
    if flash_message:
        st.session_state[FLASH_KEY] = flash_message

def refresh_tokens():
    """Pobiera nowe tokeny za pomocą refresh tokena. Zwraca True, jeśli się udało."""
    refresh_token = st.session_state.get(REFRESH_TOKEN_KEY)
    if not refresh_token:
        return False
    response = send("POST", "/auth/refresh", json={"refresh_token": refresh_token})
    if response.status_code != 200:
        return False
    store_tokens(response.json())
    return True

def login(email, password):
    """Loguje użytkownika (POST /auth/login) i zapisuje tokeny w sesji."""
    response = send("POST", "/auth/login", json={"email": email, "password": password})
    if response.status_code == 401:
        raise ApiError(401, "Nieprawidłowy e-mail lub hasło.")
    if response.status_code != 200:
        raise ApiError(response.status_code, error_message(response))
    store_tokens(response.json())

def logout():
    """Unieważnia refresh token w backendzie (POST /auth/logout) i czyści sesję."""
    refresh_token = st.session_state.get(REFRESH_TOKEN_KEY)
    if refresh_token:
        try:
            send("POST", "/auth/logout", json={"refresh_token": refresh_token})
        except ApiError:
            pass
    clear_session()

def auth_headers():
    """Nagłówek z access tokenem, którego backend wymaga przy każdym zapytaniu."""
    token = st.session_state.get(ACCESS_TOKEN_KEY)
    if token:
        return {"Authorization": "Bearer " + token}
    return {}

def request(method, path, json=None, params=None):
    response = send(method, path, json=json, params=params, headers=auth_headers())

    if response.status_code == 401:
        if not refresh_tokens():
            raise SessionExpiredError(401, "Sesja wygasła. Zaloguj się ponownie.")
        response = send(method, path, json=json, params=params, headers=auth_headers())
        if response.status_code == 401:
            raise SessionExpiredError(401, "Sesja wygasła. Zaloguj się ponownie.")

    if response.is_error:
        raise ApiError(response.status_code, error_message(response))
    if response.status_code == 204 or not response.content:
        return None  
    return response.json()

def get(path):
    return request("GET", path)

def get_all(path, filters=None):
    params = {}
    if filters:
        for name in filters:
            if filters[name] is not None:
                params[name] = filters[name]

    items = []
    offset = 0
    while True:
        params["limit"] = PAGE_SIZE
        params["offset"] = offset
        page = request("GET", path, params=params)
        items.extend(page)
        if len(page) < PAGE_SIZE:
            break
        offset = offset + PAGE_SIZE
    return items