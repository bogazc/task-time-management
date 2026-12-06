from datetime import date
import streamlit as st
from api_client import api_request, require_login

emp_id = require_login()
st.header("Moduł C: Projekty i Zespoły")

with st.form("add_project"):
    c1, c2, c3 = st.columns(3)
    name = c1.text_input("Nazwa projektu")
    client_id = c2.number_input("ID klienta", min_value=1, step=1)
    complexity = c3.selectbox("Złożoność", ["LOW", "MEDIUM", "HIGH", "ENTERPRISE"])
    est_hours = c1.number_input("Estymacja (h)", min_value=0.0, value=160.0, step=10.0)
    deadline = c2.date_input("Termin (deadline)", value=date.today())
    status = c3.selectbox("Status", ["PLANNING", "IN_PROGRESS", "ON_HOLD", "COMPLETED"])
    desc = st.text_input("Opis")
    if st.form_submit_button("Utwórz projekt"):
        resp = api_request("POST", "/projects", json={
            "client_id": int(client_id),
            "manager_id": emp_id,
            "name": name,
            "description": desc,
            "complexity_level": complexity,
            "estimated_hours": est_hours,
            "deadline": str(deadline),
            "status": status,
        })
        if resp and resp.status_code in (200, 201):
            st.success("Utworzono projekt.")
        elif resp:
            st.error(resp.text)

with st.form("add_member"):
    st.subheader("Przypisz pracownika do projektu")
    c1, c2, c3, c4 = st.columns(4)
    p_id = c1.number_input("ID projektu", min_value=1, step=1)
    e_id = c2.number_input("ID pracownika", min_value=1, step=1)
    p_role = c3.selectbox("Rola", ["TECH_LEAD", "BACKEND_DEV", "FRONTEND_DEV", "QA_TESTER", "ANALYST"])
    alloc = c4.number_input("Alokacja (%)", min_value=1, max_value=100, value=50)
    if st.form_submit_button("Przypisz"):
        resp = api_request("POST", f"/projects/{int(p_id)}/members", json={
            "employee_id": int(e_id),
            "project_role": p_role,
            "allocation_percentage": int(alloc),
        })
        if resp and resp.status_code in (200, 201):
            st.success("Dodano członka zespołu.")
        elif resp:
            st.error(resp.text)

resp = api_request("GET", "/projects")
if resp and resp.status_code == 200:
    st.dataframe(resp.json(), use_container_width=True)