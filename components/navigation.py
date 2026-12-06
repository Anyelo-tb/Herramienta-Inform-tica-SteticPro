from pathlib import Path
from html import escape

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
    static = Path(__file__).resolve().parents[1] / "static"
    css = (static / "tokens.css").read_text() + (static / "tema.css").read_text()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)
    with st.sidebar:
        st.html('<div class="firma">Punto<br>Láser<span class="firma-punto">.</span><small>SteticPro</small><span class="firma-descripcion">Agendamiento de citas</span></div>')
        for heading, entries in [("Atención diaria", NAV[:3]), ("Resultados", NAV[3:6]), ("Administración", NAV[6:])]:
            st.caption(heading)
            for path, label, icon in entries:
                route = "/" if path == "app.py" else "/" + Path(path).stem.split("_", 1)[1]
                current = ' aria-current="page"' if title == label else ""
                st.html(
                    f'<a class="nav-link" href="{route}"{current}>'
                    f'<span class="nav-icon" aria-hidden="true">{icon}</span>'
                    f'<span>{escape(label)}</span></a>'
                )
        st.divider()
        with st.expander("Preferencias de visualización"):
            for key, label in [("tecnica", "Notación técnica"), ("anonimo", "Ocultar nombres en la maqueta")]:
                st.session_state[key] = st.toggle(label, value=st.session_state.get(key, False), key=f"_{key}")
            st.caption("SteticPro · Punto Láser Center. Hora de Bogotá. Datos locales en SQLite.")


def render_page_header(title):
    st.html(f'<header class="page-heading"><h1>{escape(title)}</h1></header>')
