from __future__ import annotations

from datetime import date, timedelta

import pandas as pd
import streamlit as st

from components.auth_guard import require_login
from components.ui import (
    PROJECT_STATUS_LABELS,
    TASK_STATUS_LABELS,
    label,
    page_header,
    stop_on_api_error,
)
from services import backlog_store, reference
from services.api_client import ApiError
from services.session import ROLE_ADMIN, ROLE_PM

user = require_login()
page_header(
    f"Dzień dobry, {user.display_name.split()[0]}", f"Podsumowanie na {date.today():%d.%m.%Y}"
)

today = date.today()
week_start = today - timedelta(days=today.weekday())
my_tasks = backlog_store.list_tasks(assignee_id=user.employee_id)
open_mine = [t for t in my_tasks if t["status"] != "DONE"]
free_tasks = backlog_store.list_tasks(unassigned=True)
my_week = sum(
    float(x["hours_spent"])
    for x in backlog_store.list_time_logs(employee_id=user.employee_id)
    if x["work_date"] >= week_start
)

m1, m2, m3 = st.columns(3)
m1.metric("Moje otwarte zadania", len(open_mine))
m2.metric("Wolne zadania w puli", len(free_tasks))
m3.metric("Moje godziny w tym tygodniu", f"{my_week:g} h")

if user.role in (ROLE_ADMIN, ROLE_PM):
    try:
        projects = reference.projects()
        clients = reference.clients()
    except ApiError as api_error:
        stop_on_api_error(api_error)
    active = [p for p in projects if p["status"] in ("PLANNING", "IN_PROGRESS")]
    logs = backlog_store.list_time_logs()
    soon = [p for p in active if date.fromisoformat(p["deadline"]) <= today + timedelta(days=30)]

    m4, m5, m6 = st.columns(3)
    m4.metric("Aktywne projekty", len(active))
    m5.metric("Terminy w ciągu 30 dni", len(soon))
    m6.metric("Aktywni klienci", sum(c["status"] == "ACTIVE" for c in clients))

    st.subheader("Aktywne projekty")
    if active:
        rows = []
        for p in sorted(active, key=lambda p: p["deadline"]):
            actual = sum(
                float(x["hours_spent"]) for x in logs if x["project_id"] == p["project_id"]
            )
            planned = float(p["estimated_hours"] or 0)
            rows.append(
                {
                    "Projekt": p["name"],
                    "Status": label(PROJECT_STATUS_LABELS, p["status"]),
                    "Termin": p["deadline"],
                    "Dni do terminu": (date.fromisoformat(p["deadline"]) - today).days,
                    "Budżet godzin": min(actual / planned * 100, 100) if planned else 0,
                    "Zaraportowano / estymacja": f"{actual:g} / {planned:g} h",
                }
            )
        st.dataframe(
            pd.DataFrame(rows),
            hide_index=True,
            width="stretch",
            column_config={
                "Budżet godzin": st.column_config.ProgressColumn(
                    format="%.0f%%", min_value=0, max_value=100
                )
            },
        )
    else:
        st.info("Brak aktywnych projektów.")

st.subheader("Moje zadania")
if open_mine:
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Zadanie": f"#{t['task_id']} {t['title']}",
                    "Projekt": t["project_name"],
                    "Status": TASK_STATUS_LABELS[t["status"]],
                    "Estymacja (h)": float(t["estimated_hours"]),
                }
                for t in open_mine
            ]
        ),
        hide_index=True,
        width="stretch",
    )
else:
    st.caption("Nie masz otwartych zadań.")