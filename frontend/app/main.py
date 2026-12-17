import streamlit as st

from components.ui import SYSTEM_ROLE_LABELS, show_api_error
from services import api_client
from services.api_client import ApiError
from services.session import (
    ROLE_ADMIN,
    ROLE_EXECUTOR,
    ROLE_PM,
    CurrentUser,
    current_user,
    load_current_user,
)

st.set_page_config(
    page_title="TaskTime",
    page_icon=":material/schedule:",
    layout="wide",
    initial_sidebar_state="expanded" if current_user() else "collapsed",
)


def login_page() -> None:
    _, center, _ = st.columns([1, 1.2, 1])
    with center:
        st.title("TaskTime")
        st.caption("Zarządzanie zadaniami i czasem pracy producenta oprogramowania")

        flash = st.session_state.pop(api_client.FLASH_KEY, None)
        if flash:
            st.warning(flash)

        with st.form("login_form", border=True):
            email = st.text_input("E-mail", placeholder="jan.kowalski@firma.pl")
            password = st.text_input("Hasło", type="password")
            submitted = st.form_submit_button("Zaloguj się", type="primary", width="stretch")

        if submitted:
            if not email.strip() or not password:
                st.error("Podaj e-mail i hasło.")
                return
            try:
                api_client.login(email.strip(), password)
                load_current_user()
            except ApiError as error:
                api_client.clear_session()
                show_api_error(error)
                return
            st.rerun()


@st.dialog("Wylogowanie")
def confirm_logout() -> None:
    st.write("Czy na pewno chcesz się wylogować?")
    yes, no = st.columns(2)
    if yes.button("Tak, wyloguj", type="primary", width="stretch"):
        api_client.logout()
        st.rerun()
    if no.button("Anuluj", width="stretch"):
        st.rerun()


def render_sidebar(user: CurrentUser) -> None:
    with st.sidebar:
        st.markdown(f"**{user.display_name}**")
        st.caption(SYSTEM_ROLE_LABELS.get(user.role, user.role))
        if st.button("Wyloguj", icon=":material/logout:", width="stretch"):
            confirm_logout()


ALL_ROLES = (ROLE_ADMIN, ROLE_PM, ROLE_EXECUTOR)
MANAGERS = (ROLE_ADMIN, ROLE_PM)

# Sekcja menu, plik strony, tytuł, ikona i role, które mają dostęp do danych strony w API.
PAGES = [
    ("Start", "pages/01_Dashboard.py", "Dashboard", ":material/dashboard:", ALL_ROLES),
    ("Moduły", "pages/02_Klienci_i_CRM.py", "Klienci i CRM", ":material/handshake:", MANAGERS),
    ("Moduły", "pages/03_Projekty_i_Zespoly.py", "Projekty i Zespoły", ":material/work:", MANAGERS),
    ("Moduły", "pages/06_Technologie_i_Kadry.py","Technologie i Kadry", ":material/badge:", MANAGERS),
]


def build_navigation(user: CurrentUser) -> dict[str, list[st.Page]]:
    """Menu zależne od roli: pokazujemy tylko widoki, do których rola ma dostęp w API."""
    sections: dict[str, list[st.Page]] = {}
    for section, path, title, icon, roles in PAGES:
        if user.role in roles:
            sections.setdefault(section, []).append(
                st.Page(path, title=title, icon=icon, default=path.startswith("pages/01_"))
            )
    return sections


user = current_user()
if user is None:
    st.navigation([st.Page(login_page, title="Logowanie")], position="hidden").run()
else:
    render_sidebar(user)
    st.navigation(build_navigation(user)).run()
