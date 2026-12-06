import base64
import json
import os
import httpx
import streamlit as st

API_URL = os.getenv("API_BASE_URL", "http://localhost:8000").rstrip("/")


def get_current_employee_id() -> int | None:
    """Odczytuje pole 'sub' (employee_id) z payloadu access_token."""
    token = st.session_state.get("access_token")
    if not token:
        return None
    try:
        payload_b64 = token.split(".")[1] + "=="
        payload = json.loads(base64.urlsafe_b64decode(payload_b64))
        return int(payload["sub"])
    except Exception:
        return None


def _refresh_access_token() -> bool:
    refresh_token = st.session_state.get("refresh_token")
    if not refresh_token:
        return False
    resp = httpx.post(f"{API_URL}/auth/refresh", json={"refresh_token": refresh_token}, timeout=5.0)
    if resp.status_code == 200:
        data = resp.json()
        st.session_state["access_token"] = data["access_token"]
        st.session_state["refresh_token"] = data["refresh_token"]
        return True
    st.session_state.clear()
    st.rerun()
    return False


def api_request(method: str, path: str, **kwargs) -> httpx.Response | None:
    headers = kwargs.pop("headers", {})
    token = st.session_state.get("access_token")
    if token:
        headers["Authorization"] = f"Bearer {token}"

    try:
        resp = httpx.request(method, f"{API_URL}{path}", headers=headers, timeout=8.0, **kwargs)
        if resp.status_code == 401 and _refresh_access_token():
            headers["Authorization"] = f"Bearer {st.session_state['access_token']}"
            resp = httpx.request(method, f"{API_URL}{path}", headers=headers, timeout=8.0, **kwargs)
        return resp
    except httpx.RequestError as exc:
        st.error(f"Brak połączenia z backendem ({API_URL}): {exc}")
        return None


def require_login() -> int:
    emp_id = get_current_employee_id()
    if not emp_id:
        st.warning("Zaloguj się na stronie głównej, aby uzyskać dostęp.")
        st.stop()
    return emp_id