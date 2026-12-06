import pandas as pd
import streamlit as st
from api_client import api_request, require_login

require_login()
st.header("Raporty i Wizualizacja")

resp = api_request("GET", "/reports/project-costs")
if resp and resp.status_code == 200 and resp.json():
    df = pd.DataFrame(resp.json())
    c1, c2 = st.columns(2)
    c1.metric("Łączne godziny", f"{df['actual_hours'].sum():.1f} h")
    c2.metric("Łączny koszt pracy", f"{df['total_labor_cost'].sum():.2f} PLN")

    st.dataframe(df, use_container_width=True)
    st.bar_chart(df.set_index("project_name")[["estimated_hours", "actual_hours"]])
elif resp:
    st.info(f"Brak danych")