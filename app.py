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

    st.markdown(
        """
        Aplicación interna para organizar las citas respetando la disponibilidad de las
        tres cabinas, los tiempos de alistamiento y el uso de la máquina láser compartida.

        **Comienza por Configuración.** Completa los parámetros del modelo y revisa el
        estado de completitud. Después utiliza Agenda para recomendar y confirmar citas.
        """
    )

    st.info(
        "Configuración, Agenda, Ejecución, Evaluación, Simulación e Historial disponibles. "
        "Puedes registrar la operación real, cerrar jornadas y consultar Z1, Z2, Z3, Z, comparar agendas alternativas y exportar resultados."
    )
    st.caption("Horario en formato de 24 horas (HH:mm) · Zona horaria de referencia: America/Bogota")


if __name__ == "__main__":
    main()
