from pathlib import Path

import streamlit as st


POLICY_COMPARISON_TITLE = "Comparación de políticas de asignación"

NAV = [
    ("app.py", "Recepción", "home"),
    ("pages/02_Agenda.py", "Agenda", "calendar_month"),
    ("pages/03_Ejecucion.py", "Jornada de hoy", "schedule"),
    ("pages/04_Evaluacion.py", "Cierre del día", "insights"),
    ("pages/05_Simulacion.py", POLICY_COMPARISON_TITLE, "compare_arrows"),
    ("pages/06_Historial.py", "Jornadas anteriores", "history"),
    ("pages/01_Configuracion.py", "Ajustes del centro", "tune"),
]


def configure_page(title):
    st.set_page_config(page_title=f"{title} · Punto Láser", page_icon=str(Path(__file__).resolve().parents[1] / "static/icono.png"), layout="wide")
    css = (Path(__file__).resolve().parents[1] / "static/tema.css").read_text()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    with st.sidebar:
        st.html('<div class="firma">Punto Láser<span class="firma-punto">.</span><small>SteticPro · Gestión del centro</small></div>')
        for heading, entries in [("Atención diaria", NAV[:3]), ("Resultados", NAV[3:6]), ("Administración", NAV[6:])]:
            st.caption(heading)
            for path, label, icon in entries:
                st.page_link(path, label=label, icon=f":material/{icon}:")
        st.divider()
        with st.expander("Preferencias de visualización"):
            for key, label in [("tecnica", "Notación técnica"), ("anonimo", "Ocultar nombres en la maqueta")]:
                st.session_state[key] = st.toggle(label, value=st.session_state.get(key, False), key=f"_{key}")
            st.caption("SteticPro · Punto Láser Center. Hora de Bogotá. Datos locales en SQLite.")


def render_page_header(title):
    st.title(title)
