import streamlit as st
from components.ui import SYSTEM_ROLE_LABELS
from services.session import current_user

def require_login():
    """Zwraca zalogowanego użytkownika; jeśli nikt nie jest zalogowany, zatrzymuje stronę."""
    user = current_user()
    if user is None:
        st.warning("Zaloguj się, aby uzyskać dostęp.")
        st.stop()
    return user

def require_roles(user, allowed_roles, reason):
    """Zatrzymuje stronę, jeśli rola użytkownika nie ma dostępu do jej danych w API."""
    if user.role in allowed_roles:
        return
    role_names = []
    for role in allowed_roles:
        role_names.append(SYSTEM_ROLE_LABELS[role])
    st.info(reason + "\n\nWymagana rola: " + ", ".join(role_names) + ".", icon=":material/lock:")
    st.stop()
