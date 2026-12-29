import streamlit as st
from components.ui import SYSTEM_ROLE_LABELS, show_api_error
from services import api_client
from services.api_client import ApiError
from services.session import (
    ROLE_ADMIN,
    ROLE_ANALYST,
    ROLE_DEVELOPER,
    ROLE_PM,
    ROLE_TESTER,
    current_user,
    load_current_user,
)

if current_user() is None:
    sidebar_state = "collapsed"
else:
    sidebar_state = "expanded"

st.set_page_config(
    page_title="TaskTime",
    page_icon=":material/schedule:",
    layout="wide",
    initial_sidebar_state=sidebar_state,
)

def login_page():
    left, center, right = st.columns([1, 1.2, 1])
    with center:
        st.title("TaskTime")
        st.caption("Zarządzanie zadaniami i czasem pracy producenta oprogramowania")

        if api_client.FLASH_KEY in st.session_state:
            st.warning(st.session_state[api_client.FLASH_KEY])
            del st.session_state[api_client.FLASH_KEY]

        with st.form("login_form", border=True):
            email = st.text_input("E-mail", placeholder="jan.kowalski@firma.pl")
            password = st.text_input("Hasło", type="password")
            submitted = st.form_submit_button("Zaloguj się", type="primary", width="stretch")

        if submitted:
            email = email.strip()
            if email == "" or password == "":
                st.error("Podaj e-mail i hasło.")
                return
            try:
                api_client.login(email, password)
                load_current_user()
            except ApiError as error:
                api_client.clear_session()
                show_api_error(error)
                return
            st.rerun()

@st.dialog("Wylogowanie")

def confirm_logout():
    st.write("Czy na pewno chcesz się wylogować?")
    yes_column, no_column = st.columns(2)
    if yes_column.button("Tak, wyloguj", type="primary", width="stretch"):
        api_client.logout()
        st.rerun()
    if no_column.button("Anuluj", width="stretch"):
        st.rerun()

def render_sidebar(user):
    with st.sidebar:
        st.markdown(f"**{user.display_name}**")
        st.caption(SYSTEM_ROLE_LABELS[user.role])
        if st.button("Wyloguj", icon=":material/logout:", width="stretch"):
            confirm_logout()

MANAGERS = [ROLE_ADMIN, ROLE_PM]
WORKERS = [ROLE_DEVELOPER, ROLE_ANALYST, ROLE_TESTER]
ALL_ROLES = MANAGERS + WORKERS
PAGES = [
    {
        "section": "Start",
        "file": "pages/01_Dashboard.py",
        "title": "Dashboard",
        "icon": ":material/dashboard:",
        "roles": ALL_ROLES,
    },
    {
        "section": "Moduły",
        "file": "pages/02_Klienci_i_CRM.py",
        "title": "Klienci i CRM",
        "icon": ":material/handshake:",
        "roles": MANAGERS,
    },
    {
        "section": "Moduły",
        "file": "pages/03_Projekty_i_Zespoly.py",
        "title": "Projekty i Zespoły",
        "icon": ":material/work:",
        "roles": MANAGERS,
    },
    {
        "section": "Moduły",
        "file": "pages/04_Backlog_i_Zadania.py",
        "title": "Backlog i Zadania",
        "icon": ":material/checklist:",
        "roles": MANAGERS,
    },
    {
        "section": "Moduły",
        "file": "pages/04_Moje_Zadania.py",
        "title": "Moje zadania",
        "icon": ":material/task_alt:",
        "roles": ALL_ROLES,
    },
    {
        "section": "Moduły",
        "file": "pages/05_Ewidencja_Czasu.py",
        "title": "Ewidencja czasu",
        "icon": ":material/timer:",
        "roles": ALL_ROLES,
    },
    {
        "section": "Moduły",
        "file": "pages/06_Technologie_i_Kadry.py",
        "title": "Technologie i Kadry",
        "icon": ":material/badge:",
        "roles": MANAGERS,
    },
    {
        "section": "Moduły",
        "file": "pages/07_Raporty_i_Budzet.py",
        "title": "Raporty i budżet",
        "icon": ":material/bar_chart:",
        "roles": MANAGERS,
    },
    {
        "section": "Moduły",
        "file": "pages/08_Moje_Kompetencje.py",
        "title": "Moje kompetencje",
        "icon": ":material/psychology:",
        "roles": ALL_ROLES,
    },
]

def build_navigation(user):
    sections = {}
    for page in PAGES:
        if user.role not in page["roles"]:
            continue
        if page["section"] not in sections:
            sections[page["section"]] = []
        is_start_page = page["file"] == "pages/01_Dashboard.py"
        sections[page["section"]].append(
            st.Page(page["file"], title=page["title"], icon=page["icon"], default=is_start_page)
        )
    return sections

user = current_user()
if user is None:
    login_page_only = [st.Page(login_page, title="Logowanie")]
    st.navigation(login_page_only, position="hidden").run()
else:
    render_sidebar(user)
    st.navigation(build_navigation(user)).run()
