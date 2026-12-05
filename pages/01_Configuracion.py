"""Pantalla de configuración de SteticPro."""

from __future__ import annotations

import streamlit as st

from components.configuracion.bloques_buffer import render_buffers
from components.configuracion.cabinas import render_cabins
from components.configuracion.parametros_globales import render_global_parameters
from components.configuracion.panel_completitud import render_completion_panel
from components.configuracion.procedimientos import render_procedures
from database.connection import initialize_database
from database.seed import seed_initial_data


st.set_page_config(page_title="Configuración · SteticPro", page_icon="⚙️", layout="wide")
initialize_database()
seed_initial_data()

st.title("Configuración")
st.caption("Define los parámetros operativos y matemáticos de SteticPro.")

render_completion_panel()
st.divider()

render_global_parameters()
st.divider()

render_buffers()
st.divider()

render_procedures()
st.divider()

render_cabins()
