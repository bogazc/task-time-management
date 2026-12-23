import streamlit as st
from services import api_client, reference

USER_KEY = "auth_current_user"

ROLE_ADMIN = "ADMIN"
ROLE_PM = "PM"
ROLE_DEVELOPER = "DEVELOPER"
ROLE_ANALYST = "ANALYST"
ROLE_TESTER = "TESTER"

class CurrentUser:

    def __init__(self, employee_id, role, display_name):
        self.employee_id = employee_id
        self.role = role
        self.display_name = display_name
        self.is_admin = role == ROLE_ADMIN

def load_current_user():
    """Pobiera dane zalogowanego użytkownika (GET /auth/me) i zapisuje je w sesji."""
    person = api_client.get("/auth/me")
    name = reference.person_name(person)
    user = CurrentUser(person["employee_id"], person["system_role"], name)
    st.session_state[USER_KEY] = user
    return user

def current_user():
    return st.session_state.get(USER_KEY)
