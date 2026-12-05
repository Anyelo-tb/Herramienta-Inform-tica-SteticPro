"""Pantalla de configuración de SteticPro."""

from __future__ import annotations

import streamlit as st
from components.navigation import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from components.configuracion.bloques_buffer import render_buffers
from components.configuracion.cabinas import render_cabins
from components.configuracion.parametros_globales import render_global_parameters
from components.configuracion.panel_completitud import render_completion_panel
from components.configuracion.procedimientos import render_procedures
from components.configuracion.sugerencias_duracion import render_duration_suggestions
from database.connection import database_connection, initialize_database
from database.seed import seed_initial_data
from repositories import agenda_repository


configure_page("Ajustes del centro")
initialize_database()
seed_initial_data()

render_page_header("Ajustes del centro")
st.caption("Define el horario, los tiempos de cada tratamiento y la espera por retrasos. Puedes guardar y volver cuando quieras.")

with database_connection() as connection:
    jornadas_con_citas = agenda_repository.list_open_jornadas_with_appointments(
        connection
    )

if jornadas_con_citas:
    total_citas = sum(item["citas_registradas"] for item in jornadas_con_citas)
    citas_activas = sum(item["citas_confirmadas"] for item in jornadas_con_citas)
    st.warning(
        f"Hay {len(jornadas_con_citas)} jornada(s) abierta(s) con {total_citas} cita(s) "
        f"registrada(s), de las cuales {citas_activas} siguen confirmadas. "
        "Las jornadas conservan sus ajustes. Los cambios se aplican "
        "a jornadas nuevas."
    )

general_tab, treatments_tab, resources_tab = st.tabs(["General", "Tratamientos", "Recursos"])
with general_tab:
    with st.container(border=True, key="section_completion"):
        render_completion_panel()


    with st.container(border=True, key="section_parameters"):
        render_global_parameters()

with treatments_tab:
    with st.container(border=True, key="section_procedures"):
        render_procedures()


    with st.container(border=True, key="section_duration_suggestions"):
        render_duration_suggestions()

with resources_tab:
    with st.container(border=True, key="section_buffers"):
        render_buffers()


    with st.container(border=True, key="section_cabins"):
        render_cabins()
