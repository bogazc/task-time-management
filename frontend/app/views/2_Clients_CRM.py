import streamlit as st
from api_client import api_request, require_login

emp_id = require_login()
st.header("Moduł B: Klienci i CRM")

c1, c2 = st.columns(2)
with c1:
    with st.form("add_client"):
        st.subheader("Nowy klient")
        company = st.text_input("Nazwa firmy")
        person = st.text_input("Osoba kontaktowa")
        email = st.text_input("Email kontaktowy")
        status = st.selectbox("Status", ["LEAD", "ACTIVE", "INACTIVE"])
        if st.form_submit_button("Dodaj klienta"):
            resp = api_request("POST", "/clients", json={
                "company_name": company,
                "contact_person": person,
                "contact_email": email,
                "status": status,
            })
            if resp and resp.status_code in (200, 201):
                st.success("Zapisano klienta.")
            elif resp:
                st.error(resp.text)

with c2:
    with st.form("add_interaction"):
        st.subheader("Nowa interakcja CRM")
        client_id = st.number_input("ID klienta", min_value=1, step=1)
        itype = st.selectbox("Typ", ["MEETING", "EMAIL", "PHONE", "CHANGE_REQUEST"])
        notes = st.text_area("Notatka")
        if st.form_submit_button("Zapisz interakcję"):
            resp = api_request("POST", "/client-interactions", json={
                "client_id": int(client_id),
                "employee_id": emp_id,
                "interaction_type": itype,
                "notes": notes,
            })
            if resp and resp.status_code in (200, 201):
                st.success("Dodano wpis CRM.")
            elif resp:
                st.error(resp.text)

resp = api_request("GET", "/clients")
if resp and resp.status_code == 200:
    st.dataframe(resp.json(), use_container_width=True)