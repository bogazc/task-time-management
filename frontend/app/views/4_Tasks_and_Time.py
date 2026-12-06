from datetime import date
import streamlit as st
from api_client import api_request, require_login

emp_id = require_login()
st.header("Moduł D: Zadania i Ewidencja Czasu")

tab_tasks, tab_time = st.tabs(["Zadania", "Czas pracy"])

with tab_tasks:
    with st.form("create_task"):
        c1, c2, c3 = st.columns(3)
        project_id = c1.number_input("ID projektu", min_value=1, step=1)
        title = c2.text_input("Tytuł zadania")
        est = c3.number_input("Estymacja (h)", min_value=0.0, value=4.0, step=0.5)
        status = c1.selectbox("Status", ["BACKLOG", "TODO", "IN_PROGRESS", "REVIEW", "DONE"])
        desc = c2.text_input("Opis zadania")
        if st.form_submit_button("Dodaj zadanie"):
            resp = api_request("POST", "/tasks", json={
                "project_id": int(project_id),
                "title": title,
                "description": desc,
                "status": status,
                "estimated_hours": est,
            })
            if resp and resp.status_code in (200, 201):
                st.success("Dodano zadanie.")
            elif resp:
                st.error(resp.text)

    c_claim1, c_claim2 = st.columns([1, 3])
    claim_id = c_claim1.number_input("ID wolnego zadania", min_value=1, step=1)
    if c_claim2.button("Pobierz zadanie do siebie"):
        resp = api_request("POST", f"/tasks/{int(claim_id)}/claim")
        if resp and resp.status_code == 200:
            st.success("Przypisano zadanie.")
        elif resp:
            st.error(resp.text)

    resp = api_request("GET", "/tasks")
    if resp and resp.status_code == 200:
        st.dataframe(resp.json(), use_container_width=True)

with tab_time:
    with st.form("log_time"):
        c1, c2, c3 = st.columns(3)
        task_id = c1.number_input("ID zadania", min_value=1, step=1)
        work_date = c2.date_input("Data", value=date.today())
        hours = c3.number_input("Godziny (0.5 - 24)", min_value=0.5, max_value=24.0, value=2.0, step=0.5)
        work_desc = st.text_input("Opis wykonanej pracy")
        if st.form_submit_button("Zapisz czas"):
            resp = api_request("POST", "/time-logs", json={
                "task_id": int(task_id),
                "employee_id": emp_id,
                "work_date": str(work_date),
                "hours_spent": hours,
                "work_description": work_desc,
            })
            if resp and resp.status_code in (200, 201):
                st.success("Zarejestrowano czas.")
            elif resp:
                st.error(resp.text)

    resp = api_request("GET", "/time-logs")
    if resp and resp.status_code == 200:
        st.dataframe(resp.json(), use_container_width=True)