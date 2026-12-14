from __future__ import annotations

import base64
import json
from dataclasses import dataclass

import streamlit as st

from services import api_client
from services.api_client import ApiError

USER_KEY = "auth_current_user"

ROLE_ADMIN = "ADMIN"
ROLE_PM = "PM"
# DEVELOPER, ANALYST i TESTER mają w backendzie identyczne (zerowe) uprawnienia,
# więc bez /auth/me nie da się ich rozróżnić. Traktujemy je jako jedną grupę.
ROLE_EXECUTOR = "EXECUTOR"


@dataclass(frozen=True)
class CurrentUser:
    employee_id: int
    role: str
    display_name: str

    @property
    def is_admin(self) -> bool:
        return self.role == ROLE_ADMIN


def _employee_id_from_token(token: str) -> int | None:
    """Odczytuje ``sub`` z payloadu JWT (bez weryfikacji podpisu, robi to backend)."""
    try:
        payload_b64 = token.split(".")[1]
        payload_b64 += "=" * (-len(payload_b64) % 4)
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return int(payload["sub"])
    except (IndexError, KeyError, TypeError, ValueError):
        return None


def _can_access(path: str) -> bool:
    try:
        api_client.get_page(path, None, limit=1, offset=0)
    except ApiError as error:
        if error.is_forbidden:
            return False
        raise
    return True


def _find_display_name(path: str, employee_id: int) -> str | None:
    for person in api_client.get_all(path):
        if person["employee_id"] == employee_id:
            return f"{person['first_name']} {person['last_name']}"
    return None


def load_current_user() -> CurrentUser:
    """Ustala rolę po zalogowaniu i zapisuje użytkownika w sesji.

    TODO: backend endpoint GET /auth/me (rola i dane zalogowanego pracownika).
    Do tego czasu rolę wykrywamy próbnymi zapytaniami:
    GET /employees odpowiada 200 tylko dla ADMIN, GET /projects dla ADMIN i PM.
    """
    token = st.session_state.get(api_client.ACCESS_TOKEN_KEY, "")
    employee_id = _employee_id_from_token(token)
    if employee_id is None:
        raise ApiError(401, "Niepoprawny token logowania.")

    if _can_access("/employees"):
        role = ROLE_ADMIN
        name = _find_display_name("/employees", employee_id)
    elif _can_access("/projects"):
        role = ROLE_PM
        name = _find_display_name("/client-interactions/participants", employee_id)
    else:
        role = ROLE_EXECUTOR
        name = None

    user = CurrentUser(
        employee_id=employee_id,
        role=role,
        display_name=name or f"Pracownik #{employee_id}",
    )
    st.session_state[USER_KEY] = user
    return user


def current_user() -> CurrentUser | None:
    return st.session_state.get(USER_KEY)
