"""Formulario de parámetros generales de la jornada."""

from __future__ import annotations

from typing import Any

import streamlit as st

from repositories import configuracion_repository
from services.configuracion_service import save_parameters
from services.validation import ValidationError


def _display(value: Any) -> str:
    return "" if value is None else str(value)


def render_global_parameters() -> None:
    parameters = configuracion_repository.get_global_parameters()
    st.subheader("Parámetros generales")
    st.caption(
        "Configura el horario general y los valores del modelo. Puedes guardar "
        "parcialmente; los campos vacíos seguirán pendientes y no se reemplazan automáticamente."
    )

    with st.form("form_parametros_globales"):
        st.markdown("**Horario de atención**")
        opening_col, closing_col = st.columns(2)
        with opening_col:
            opening = st.text_input(
                "Hora de apertura (HH:mm)",
                value=_display(parameters.get("apertura")),
                placeholder="HH:mm",
                help="Hora de apertura del centro, en formato de 24 horas.",
            )
        with closing_col:
            closing = st.text_input(
                "Hora de cierre (HH:mm)",
                value=_display(parameters.get("cierre")),
                placeholder="HH:mm",
                help="Debe ser posterior a la hora de apertura.",
            )

        st.markdown("**Parámetros para dimensionar los bloques**")
        first_row = st.columns(3)
        with first_row[0]:
            k_value = st.text_input(
                "Factor de seguridad k",
                value=_display(parameters.get("k")),
                placeholder="Sin definir",
                help="Multiplica la desviación estándar σ en el cálculo de Δ.",
            )
        with first_row[1]:
            delta_value = st.text_input(
                "Margen de higienización δ (min)",
                value=_display(parameters.get("delta")),
                placeholder="Sin definir",
                help="Margen adicional asociado al uso de la máquina láser.",
            )
        with first_row[2]:
            grid_value = st.text_input(
                "Grilla de tiempo g (min)",
                value=_display(parameters.get("grilla_g")),
                placeholder="Sin definir",
                help="Intervalo de minutos utilizado para alinear los inicios candidatos.",
            )

        st.markdown("**Parámetros para evaluar la jornada**")
        second_row = st.columns(4)
        with second_row[0]:
            tau_value = st.text_input(
                "Tolerancia τ (min)",
                value=_display(parameters.get("tau")),
                placeholder="Sin definir",
                help="Retraso máximo permitido para conservar la cita.",
            )
        with second_row[1]:
            w1_value = st.text_input(
                "Peso w1 · espera",
                value=_display(parameters.get("w1")),
                placeholder="Sin definir",
                help="Peso del componente Z1: espera promedio.",
            )
        with second_row[2]:
            w2_value = st.text_input(
                "Peso w2 · tiempo extra",
                value=_display(parameters.get("w2")),
                placeholder="Sin definir",
                help="Peso del componente Z2: tiempo extra promedio.",
            )
        with second_row[3]:
            w3_value = st.text_input(
                "Peso w3 · inactividad",
                value=_display(parameters.get("w3")),
                placeholder="Sin definir",
                help="Peso del componente Z3: tiempo inactivo promedio.",
            )

        submitted = st.form_submit_button(
            "Guardar parámetros", type="primary",
            disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                      and not st.session_state.get("confirm_snapshot_config_change", False)),
        )

    if submitted:
        try:
            save_parameters(
                {
                    "apertura": opening,
                    "cierre": closing,
                    "k": k_value,
                    "delta": delta_value,
                    "grilla_g": grid_value,
                    "tau": tau_value,
                    "w1": w1_value,
                    "w2": w2_value,
                    "w3": w3_value,
                }
            )
        except ValidationError as exc:
            st.error(str(exc))
        else:
            st.success("Parámetros guardados. Los campos vacíos permanecen sin definir.")
            st.rerun()
