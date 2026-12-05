from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from components.maqueta import mostrar_centro
from components.ui import configure_page, render_page_header, NAV
from database.connection import initialize_database
from database.seed import seed_initial_data
from services.completitud_service import get_completion_status
from services.escena_service import frase_del_dia

configure_page("Recepción")
initialize_database()
seed_initial_data()
now = datetime.now(ZoneInfo("America/Bogota"))
render_page_header("Buenos días." if 5 <= now.hour < 12 else "Buenas tardes." if 12 <= now.hour < 19 else "Buenas noches.")
summary = st.empty()
payload, event = mostrar_centro(now.date(), "inicio")
summary.write(frase_del_dia(payload))
st.caption("Así se ve hoy tu centro. Mueve la barra para recorrer el día.")
a, b = st.columns(2)
a.page_link(NAV[1][0], label="Agendar una cita", icon=":material/calendar_month:")
b.page_link(NAV[2][0], label="Ver la jornada de hoy", icon=":material/schedule:")
status = get_completion_status()
missing = len(status["scheduling_missing"]) + sum(len(p["missing"]) for p in status["procedures"])
if missing:
    st.info(f"Faltan {missing} datos para dejar listos todos los tratamientos.")
    st.page_link(NAV[-1][0], label="Completar ajustes", icon=":material/tune:")
for path, label, icon in NAV[3:6]:
    st.page_link(path, label=label, icon=f":material/{icon}:")
