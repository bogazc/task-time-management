import streamlit as st
from api_client import api_request, get_current_employee_id

st.set_page_config(page_title="TaskTime", layout="wide")


@st.dialog("Potwierdzenie wylogowania")
def confirm_logout() -> None:
    st.write("Czy na pewno chcesz się wylogować?")
    col_yes, col_no = st.columns(2)
    if col_yes.button("Tak, wyloguj", type="primary", use_container_width=True):
        st.session_state.clear()
        st.rerun()
    if col_no.button("Anuluj", use_container_width=True):
        st.rerun()


def login_page() -> None:
    st.title("TaskTime – Logowanie")
    with st.form("login_form"):
        email = st.text_input("Email", value="admin@tasktime.com")
        password = st.text_input("Hasło", type="password")
        submitted = st.form_submit_button("Zaloguj")

    if submitted:
        resp = api_request("POST", "/auth/login", json={"email": email, "password": password})
        if resp is not None and resp.status_code == 200:
            tokens = resp.json()
            st.session_state["access_token"] = tokens["access_token"]
            st.session_state["refresh_token"] = tokens["refresh_token"]
            st.rerun()
        elif resp is not None:
            st.error("Nieprawidłowy email lub hasło.")


if not get_current_employee_id():
    pg = st.navigation([st.Page(login_page, title="Logowanie")], position="hidden")
    pg.run()
else:
    pg = st.navigation([
        st.Page("views/1_Employees_and_Tech.py", title="Employees and Tech"),
        st.Page("views/2_Clients_CRM.py", title="Clients CRM"),
        st.Page("views/3_Projects.py", title="Projects"),
        st.Page("views/4_Tasks_and_Time.py", title="Tasks and Time"),
        st.Page("views/5_Raports.py", title="Raports"),
    ])

    _, top_right = st.columns([8, 1])
    with top_right:
        if st.button("Wyloguj", use_container_width=True):
            confirm_logout()

    pg.run()