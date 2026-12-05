"""Editor de bloques buffer de un horario general."""

from __future__ import annotations

import streamlit as st

from repositories import configuracion_repository
from services.configuracion_service import create_buffer, delete_buffer, update_buffer
from services.validation import ValidationError


def render_buffers() -> None:
    st.subheader("Pausas del centro")
    st.caption(
        "Las pausas se aplican al horario general de todos los días. "
        "No pueden asignarse a citas. Registra las horas en formato HH:mm."
    )

    with st.expander("Agregar una pausa", expanded=False):
        with st.form("form_nuevo_buffer"):
            label = st.text_input("Etiqueta", placeholder="Ej. Almuerzo")
            start_col, end_col = st.columns(2)
            with start_col:
                start = st.text_input("Hora inicial (HH:mm)", placeholder="HH:mm")
            with end_col:
                end = st.text_input("Hora final (HH:mm)", placeholder="HH:mm")
            submitted = st.form_submit_button(
                "Agregar pausa", type="primary",
                disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                          and not st.session_state.get("confirm_snapshot_config_change", False)),
            )
        if submitted:
            try:
                create_buffer({"etiqueta": label, "inicio_hora": start, "fin_hora": end})
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.success("Pausa agregada.")
                st.rerun()

    buffers = configuracion_repository.list_buffers()
    if not buffers:
        st.info("Todavía no hay pausas guardadas.")
        return

    st.markdown("**Buffers registrados**")
    for buffer in buffers:
        with st.expander(
            f"{buffer['etiqueta']} · {buffer['inicio_hora']}–{buffer['fin_hora']}",
            expanded=False,
        ):
            form_key = f"form_buffer_{buffer['id']}"
            with st.form(form_key):
                label = st.text_input(
                    "Etiqueta", value=buffer["etiqueta"], key=f"buffer_label_{buffer['id']}"
                )
                start_col, end_col = st.columns(2)
                with start_col:
                    start = st.text_input(
                        "Hora inicial (HH:mm)", value=buffer["inicio_hora"],
                        key=f"buffer_start_{buffer['id']}",
                    )
                with end_col:
                    end = st.text_input(
                        "Hora final (HH:mm)", value=buffer["fin_hora"],
                        key=f"buffer_end_{buffer['id']}",
                    )
                save = st.form_submit_button(
                    "Guardar cambios",
                    disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                              and not st.session_state.get("confirm_snapshot_config_change", False)),
                )
            delete_col, _ = st.columns([1, 4])
            with delete_col:
                delete = st.button(
                    "Eliminar", key=f"delete_buffer_{buffer['id']}",
                    disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                              and not st.session_state.get("confirm_snapshot_config_change", False)),
                )

            if save:
                try:
                    update_buffer(
                        buffer["id"],
                        {"etiqueta": label, "inicio_hora": start, "fin_hora": end},
                    )
                except ValidationError as exc:
                    st.error(str(exc))
                else:
                    st.success("Pausa actualizada.")
                    st.rerun()
            if delete:
                delete_buffer(buffer["id"])
                st.success("Pausa eliminada.")
                st.rerun()
