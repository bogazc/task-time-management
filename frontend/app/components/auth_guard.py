from __future__ import annotations

from collections.abc import Iterable

import streamlit as st

from components.ui import SYSTEM_ROLE_LABELS
from services.session import CurrentUser, current_user


def require_login() -> CurrentUser:
    user = current_user()
    if user is None:
        st.warning("Zaloguj się, aby uzyskać dostęp.")
        st.stop()
    return user


def require_roles(user: CurrentUser, allowed: Iterable[str], reason: str) -> None:
    """Zatrzymuje widok, jeśli rola użytkownika nie ma dostępu do jego danych w API."""
    allowed = list(allowed)
    if user.role in allowed:
        return
    roles = ", ".join(SYSTEM_ROLE_LABELS.get(role, role) for role in allowed)
    st.info(f"{reason}\n\nWymagana rola: {roles}.", icon=":material/lock:")
    st.stop()
