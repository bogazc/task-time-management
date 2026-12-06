import sys
from pathlib import Path

import streamlit as st

sys.path.append(str(Path(__file__).resolve().parents[1]))
from api_client import api_request, require_login

require_login()
st.header("Moduł A: Pracownicy i Technologie")

tab_emp, tab_tech = st.tabs(["Pracownicy", "Technologie"])

with tab_emp:
    with st.form("register_emp"):
        st.subheader("Dodaj pracownika (wymaga roli ADMIN)")
        c1, c2 = st.columns(2)
        first_name = c1.text_input("Imię")
        last_name = c2.text_input("Nazwisko")
        email = c1.text_input("Email")
        password = c2.text_input("Hasło (12–128 znaków)", type="password")
        role = c1.selectbox("Rola", ["DEVELOPER", "PM", "ANALYST", "TESTER", "ADMIN"])
        rate = c2.number_input("Stawka godzinowa (PLN)", min_value=0.0, value=100.0, step=10.0)
        if st.form_submit_button("Zarejestruj"):
            resp = api_request(
                "POST",
                "/auth/register",
                json={
                    "first_name": first_name,
                    "last_name": last_name,
                    "email": email,
                    "password": password,
                    "system_role": role,
                    "hourly_rate": rate,
                },
            )
            if resp and resp.status_code == 201:
                st.success("Zarejestrowano pracownika.")
            elif resp:
                st.error(f"Błąd ({resp.status_code}): {resp.text}")

    resp = api_request("GET", "/employees")
    if resp and resp.status_code == 200:
        st.dataframe(resp.json(), use_container_width=True)
    elif resp:
        st.info(f"Endpoint GET /employees zwrócił kod HTTP {resp.status_code}.")

with tab_tech:
    with st.form("add_tech"):
        name = st.text_input("Nazwa technologii")
        category = st.selectbox(
            "Kategoria",
            ["BACKEND", "FRONTEND", "DATABASE", "DEVOPS", "TESTING", "COMMUNICATION"],
        )
        guidelines = st.text_area("Wytyczne architektoniczne")
        if st.form_submit_button("Zapisz technologię"):
            resp = api_request(
                "POST",
                "/technologies",
                json={
                    "name": name,
                    "category": category,
                    "recommendation_guidelines": guidelines,
                },
            )
            if resp and resp.status_code in (200, 201):
                st.success("Zapisano technologię.")
            elif resp:
                st.error(f"Błąd ({resp.status_code}): {resp.text}")

    resp = api_request("GET", "/technologies")
    if resp and resp.status_code == 200:
        st.dataframe(resp.json(), use_container_width=True)
    elif resp:
        st.info(f"Endpoint GET /technologies zwrócił kod HTTP {resp.status_code}.")