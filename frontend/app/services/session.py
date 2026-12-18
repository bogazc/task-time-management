import base64
import json
import streamlit as st
from services import api_client
from services.api_client import ApiError

USER_KEY = "auth_current_user"

ROLE_ADMIN = "ADMIN"
ROLE_PM = "PM"
ROLE_EXECUTOR = "EXECUTOR"

class CurrentUser:
    """Zalogowany użytkownik: jego ID, rola i imię z nazwiskiem."""

    def __init__(self, employee_id, role, display_name):
        self.employee_id = employee_id
        self.role = role
        self.display_name = display_name
        self.is_admin = role == ROLE_ADMIN

def employee_id_from_token(token):
    try:
        payload_part = token.split(".")[1]
        while len(payload_part) % 4 != 0:
            payload_part = payload_part + "="
        payload = json.loads(base64.urlsafe_b64decode(payload_part))
        return int(payload["sub"])
    except (IndexError, KeyError, TypeError, ValueError):
        return None

def can_access(path):
    """Sprawdza, czy zalogowany użytkownik może odczytać daną listę w API."""
    try:
        api_client.request("GET", path, params={"limit": 1})
    except ApiError as error:
        if error.status_code == 403:
            return False
        raise
    return True

def find_display_name(path, employee_id):
    """Szuka imienia i nazwiska pracownika na liście pobranej z API."""
    for person in api_client.get_all(path):
        if person["employee_id"] == employee_id:
            return person["first_name"] + " " + person["last_name"]
    return None

def load_current_user():
    token = st.session_state.get(api_client.ACCESS_TOKEN_KEY, "")
    employee_id = employee_id_from_token(token)
    if employee_id is None:
        raise ApiError(401, "Niepoprawne dane logowania. Zaloguj się ponownie.")

    if can_access("/employees"):
        role = ROLE_ADMIN
        name = find_display_name("/employees", employee_id)
    elif can_access("/projects"):
        role = ROLE_PM
        name = find_display_name("/client-interactions/participants", employee_id)
    else:
        role = ROLE_EXECUTOR
        name = None

    if name is None:
        name = f"Pracownik #{employee_id}"

    user = CurrentUser(employee_id, role, name)
    st.session_state[USER_KEY] = user
    return user

def current_user():
    return st.session_state.get(USER_KEY)
