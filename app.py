from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from components.maqueta import mostrar_centro
from components.navigation import configure_page, render_page_header, NAV
from database.connection import initialize_database
from database.seed import seed_initial_data
from services.completitud_service import get_completion_status
from services.agenda_service import get_day_agenda, minute_offset_to_clock

configure_page("Recepción")
initialize_database()
seed_initial_data()
now = datetime.now(ZoneInfo("America/Bogota"))
render_page_header("Inicio")
st.caption(f"{now.strftime('%d/%m/%Y')} · Recepción")
a, b = st.columns(2)
a.page_link(NAV[1][0], label="Agendar una cita", icon=":material/calendar_month:")
b.page_link(NAV[2][0], label="Ver la jornada de hoy", icon=":material/schedule:")
payload, event = mostrar_centro(now.date(), "inicio")
agenda = get_day_agenda(now.date())
appointments = [item for item in agenda["appointments"] if item["estado"] == "confirmada"]
st.subheader("Citas de hoy")
if appointments:
    procedures = {int(p["id"]): p["nombre"] for p in agenda["snapshot"].get("procedures", [])}
    opening = agenda["snapshot"]["parameters"]["apertura"]
    st.dataframe([
        {"Cita": item["numero_dia"], "Hora": minute_offset_to_clock(item["s_n"], opening),
         "Cliente": item["cliente_nombre"], "Tratamiento": procedures.get(item["procedimiento_id"], ""),
         "Cabina": item["c_n"]}
        for item in appointments
    ], hide_index=True, use_container_width=True)
else:
    st.info("Aún no hay citas para hoy. Selecciona «Agendar una cita» para preparar la jornada.")
status = get_completion_status()
missing = len(status["scheduling_missing"]) + sum(len(p["missing"]) for p in status["procedures"])
if missing:
    st.info(f"Faltan {missing} datos para dejar listos todos los tratamientos.")
    st.page_link(NAV[-1][0], label="Completar ajustes", icon=":material/tune:")
