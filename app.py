from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st
from html import escape
from components.maqueta import mostrar_centro
from components.navigation import configure_page, NAV
from database.connection import initialize_database
from database.seed import seed_initial_data
from services.completitud_service import get_completion_status
from services.agenda_service import get_day_agenda, minute_offset_to_clock
from services.ejecucion_service import get_day_execution
from services.recepcion_service import build_reception_summary

configure_page("Recepción")
initialize_database()
seed_initial_data()
now = datetime.now(ZoneInfo("America/Bogota"))
agenda = get_day_agenda(now.date())
appointments = [item for item in agenda["appointments"] if item["estado"] == "confirmada"]
parameters = agenda["snapshot"].get("parameters") or {}
schedule_label = (
    f'Atención de {parameters["apertura"]} a {parameters["cierre"]}'
    if parameters.get("apertura") and parameters.get("cierre")
    else "Define el horario en Ajustes del centro."
)
weekdays = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]
months = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]
st.html(
    '<header class="reception-heading"><div><h1>Inicio</h1>'
    f'<p>{escape(schedule_label)}</p></div>'
    f'<div class="day-stamp"><span>{weekdays[now.weekday()]}</span><strong>{now.day:02d}</strong>'
    f'<span>{months[now.month - 1]} · {now.year}</span></div></header>'
)
a, b = st.columns(2)
a.page_link(NAV[1][0], label="Agendar una cita", icon=":material/calendar_month:")
b.page_link(NAV[2][0], label="Ver la jornada de hoy", icon=":material/schedule:")
reception = build_reception_summary(get_day_execution(now.date()))
next_column, progress_column = st.columns([1.2, 1], gap="medium")
with next_column, st.container(border=True, key="section_next_appointment"):
    st.subheader("Próxima cita")
    upcoming = reception["next"]
    if upcoming is not None:
        clock = minute_offset_to_clock(upcoming["s_n"], parameters["apertura"])
        st.html(
            f'<div class="next-appointment"><time>{escape(clock)}</time><div>'
            f'<strong>{escape(upcoming["cliente_nombre"])}</strong>'
            f'<p>{escape(upcoming["procedimiento"].get("nombre", "Procedimiento"))}</p>'
            f'<small>Cita #{upcoming["numero_dia"]} · Cabina {upcoming["c_n"]}</small></div></div>'
        )
        if upcoming.get("llegada_real"):
            st.caption("Llegada registrada · En espera del inicio del servicio")
        elif clock < now.strftime("%H:%M"):
            st.caption("Hora programada transcurrida · Pendiente de registrar atención")
        st.html(f'<a class="reception-action" href="/Ejecucion?pendientes=1#cita-{int(upcoming["cita_id"])}">Registrar esta cita</a>')
    elif reception["counts"]["pendientes"]:
        st.write("Las citas pendientes ya tienen inicio registrado.")
    else:
        st.write("No hay citas pendientes de atención para hoy.")
with progress_column, st.container(border=True, key="section_day_progress"):
    st.subheader("Progreso de la jornada")
    count_columns = st.columns(2)
    for index, (label, count) in enumerate(reception["counts"].items()):
        count_columns[index % 2].metric(label.capitalize(), count)
    if reception["total"]:
        st.progress(reception["progress"], text=f'{reception["resolved"]} de {reception["total"]} citas con registro final')
    else:
        st.caption("El progreso aparecerá al agendar la primera cita de hoy.")
    if reception["counts"]["pendientes"]:
        st.html('<a class="reception-action" href="/Ejecucion?pendientes=1">Ver registros pendientes</a>')
cabin_links = []
for cabin in agenda["snapshot"].get("cabins", []):
    booked = [item for item in appointments if item["c_n"] == cabin["id"]]
    minutes = sum(item["delta_reservado"] for item in booked)
    cabin_links.append(
        f'<article class="cabin-summary"><span class="cabin-number" aria-hidden="true">{cabin["id"]:02d}</span>'
        f'<div><strong>{escape(cabin["nombre"])}</strong><span>{len(booked)} citas · {minutes} min reservados</span></div>'
        '</article>'
    )
if cabin_links:
    st.html('<section class="cabin-strip" aria-label="Resumen de reservas por cabina">' + ''.join(cabin_links) + '</section>')
center, daily = st.columns([2.1, 1], gap="large")
with center:
    payload, event = mostrar_centro(now.date(), "inicio", agenda=agenda)
with daily, st.container(border=True, key="section_today"):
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
        st.html('<div class="agenda-empty"><strong>Un día por organizar.</strong><p>Las citas de hoy aparecerán aquí con su hora, tratamiento y cabina.</p></div>')
        st.page_link(NAV[1][0], label="Agendar la primera cita", icon=":material/add:")
status = get_completion_status()
missing = len(status["scheduling_missing"]) + sum(len(p["missing"]) for p in status["procedures"])
if missing:
    st.info(f"Faltan {missing} datos para dejar listos todos los tratamientos.")
    st.page_link(NAV[-1][0], label="Completar ajustes", icon=":material/tune:")
