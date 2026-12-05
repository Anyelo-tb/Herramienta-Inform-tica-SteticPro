from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from html import escape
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
agenda = get_day_agenda(now.date())
appointments = [item for item in agenda["appointments"] if item["estado"] == "confirmada"]
center, daily = st.columns([2.1, 1], gap="large")
with center:
    payload, event = mostrar_centro(now.date(), "inicio", agenda=agenda)
with daily:
    st.subheader("Citas de hoy")
    if appointments:
        st.caption(f"{len(appointments)} citas confirmadas")
        procedures = {int(p["id"]): p["nombre"] for p in agenda["snapshot"].get("procedures", [])}
        opening = agenda["snapshot"]["parameters"]["apertura"]
        for item in appointments:
            clock = minute_offset_to_clock(item["s_n"], opening)
            st.html(
                f'<article class="cita-recepcion"><time>{escape(clock)}</time><div>'
                f'<strong>{escape(item["cliente_nombre"])}</strong>'
                f'<p>{escape(procedures.get(item["procedimiento_id"], ""))}</p>'
                f'<small>Cita #{item["numero_dia"]} · Cabina {item["c_n"]}</small></div></article>'
            )
    else:
        st.write("Tu agenda de hoy está libre.")
        st.caption("Las citas que confirmes para esta fecha aparecerán aquí, en orden de atención.")
status = get_completion_status()
missing = len(status["scheduling_missing"]) + sum(len(p["missing"]) for p in status["procedures"])
if missing:
    st.info(f"Faltan {missing} datos para dejar listos todos los tratamientos.")
    st.page_link(NAV[-1][0], label="Completar ajustes", icon=":material/tune:")
