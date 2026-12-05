"""Punto de entrada de la aplicación SteticPro."""

from __future__ import annotations

import streamlit as st

from database.connection import initialize_database
from database.seed import seed_initial_data


def main() -> None:
    st.set_page_config(
        page_title="SteticPro",
        page_icon="🗓️",
        layout="wide",
        initial_sidebar_state="expanded",
    )

    initialize_database()
    seed_initial_data()

    st.title("SteticPro")
    st.caption("Programación y evaluación de agendas · Punto Láser Center S.A.S.")

    st.info(
        "La estructura inicial está lista. La configuración de parámetros y los "
        "demás módulos se incorporarán en las siguientes fases."
    )

    st.subheader("Estado del proyecto")
    left, right = st.columns(2)
    with left:
        st.metric("Fase actual", "0 · Estructura y base de datos")
    with right:
        st.metric("Persistencia", "SQLite local")

    st.markdown(
        """
        **Módulos previstos**

        - Configuración de parámetros, procedimientos, buffers y cabinas.
        - Agenda y recomendación de bloques factibles.
        - Registro de ejecución y evaluación de la jornada.
        - Simulación de alternativas de agenda.
        """
    )

    st.caption("Aplicación interna · Zona horaria de referencia: America/Bogota")


if __name__ == "__main__":
    main()
