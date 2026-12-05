"""Panel de parámetros pendientes para agendamiento y evaluación."""

from __future__ import annotations

import streamlit as st

from services.completitud_service import get_completion_status


def render_completion_panel() -> None:
    status = get_completion_status()
    st.subheader("Estado de completitud")
    st.caption(
        "Este panel anticipa los requisitos de Agenda, Ejecución y Evaluación. "
        "La configuración puede guardarse aunque todavía esté incompleta."
    )

    scheduling_ready = status["scheduling_global_ready"]
    if scheduling_ready:
        st.success("Parámetros globales de agendamiento completos.")
    else:
        st.warning("Faltan parámetros globales para poder agendar.")
        for missing in status["scheduling_missing"]:
            st.markdown(f"- {missing}")

    st.markdown("**Estado de los procedimientos activos**")
    if not status["procedures"]:
        st.info("No hay procedimientos activos.")
    for procedure in status["procedures"]:
        missing = list(procedure["missing"])
        if not scheduling_ready:
            description = "Datos del procedimiento completos" if not missing else (
                "Pendiente: " + ", ".join(missing)
            )
            icon = "✅" if not missing else "⚠️"
            description += "; faltan parámetros globales"
        elif missing:
            icon = "⚠️"
            description = "Pendiente: " + ", ".join(missing)
        else:
            icon = "✅"
            description = "Listo para agendar"
        machine_note = " · requiere máquina" if procedure["requiere_maquina"] else ""
        st.write(f"{icon} **{procedure['nombre']}**{machine_note} — {description}")

    st.markdown("**Estado para evaluación**")
    if status["evaluation_ready"]:
        st.success("Tolerancia y pesos definidos.")
    else:
        st.warning("Faltan parámetros para evaluar una jornada:")
        for missing in status["evaluation_missing"]:
            st.markdown(f"- {missing}")

    st.caption(
        "Regla: τ se exige antes de agendar para congelar la regla de puntualidad en el snapshot. "
        "También se exigirán los datos del procedimiento elegido; para evaluar se exigirán τ y los tres pesos."
    )
