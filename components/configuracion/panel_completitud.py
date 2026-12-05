"""Panel de parámetros pendientes para agendamiento y evaluación."""

from __future__ import annotations

import streamlit as st
from components.lenguaje import pendiente

from services.completitud_service import get_completion_status


def render_completion_panel() -> None:
    status = get_completion_status()
    st.subheader("Lo que falta para agendar")
    st.caption(
        "Este panel anticipa los requisitos de Agenda, Ejecución y Evaluación. "
        "La configuración puede guardarse aunque todavía esté incompleta."
    )

    scheduling_ready = status["scheduling_global_ready"]
    if scheduling_ready:
        st.success("El horario y los tiempos del centro están listos.")
    else:
        st.warning("Antes de agendar, completa estos ajustes:")
        for missing in status["scheduling_missing"]:
            st.markdown(f"- {pendiente(missing)}")

    st.markdown("**Estado de los procedimientos activos**")
    if not status["procedures"]:
        st.info("No hay procedimientos activos.")
    procedure_rows = []
    for procedure in status["procedures"]:
        missing = [pendiente(x) for x in procedure["missing"]]
        if not scheduling_ready:
            description = "Datos del procedimiento completos" if not missing else (
                "Pendiente: " + ", ".join(missing)
            )
            icon = "Listo ·" if not missing else "Pendiente ·"
            description += "; faltan parámetros globales"
        elif missing:
            icon = "Pendiente ·"
            description = "Pendiente: " + ", ".join(missing)
        else:
            icon = "Listo ·"
            description = "Listo para agendar"
        machine_label = "Sin definir"
        if procedure["requiere_maquina"] is not None:
            machine_label = "Sí" if procedure["requiere_maquina"] else "No"
        procedure_rows.append({
            "Procedimiento": procedure["nombre"],
            "Estado": icon.removesuffix(" ·"),
            "Máquina láser": machine_label,
            "Detalle": description,
        })
    if procedure_rows:
        st.dataframe(procedure_rows, hide_index=True, use_container_width=True)

    st.markdown("**Estado para evaluación**")
    if status["evaluation_ready"]:
        st.success("Tolerancia y pesos definidos.")
    else:
        st.warning("Faltan parámetros para evaluar una jornada:")
        for missing in status["evaluation_missing"]:
            st.markdown(f"- {pendiente(missing)}")

    st.caption("Las jornadas conservan los ajustes que tenían al agendar la primera cita.")
