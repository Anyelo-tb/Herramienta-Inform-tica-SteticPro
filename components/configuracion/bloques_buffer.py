"""Editor de pausas y almuerzos por cabina."""

from __future__ import annotations

import streamlit as st

from repositories import configuracion_repository
from services.configuracion_service import create_buffer, delete_buffer, update_buffer
from services.validation import ValidationError


def render_buffers() -> None:
    st.subheader("Pausas del centro")
    st.caption(
        "Configura almuerzos y otras pausas para una cabina o para todo el centro. "
        "Se repiten cada día y bloquean las citas del recurso seleccionado. "
        "Los cambios se aplican a jornadas nuevas; las ya agendadas conservan sus reglas."
    )
    cabins = configuracion_repository.list_cabins()
    cabin_names = {None: "Todo el centro", **{c["id"]: c["nombre"] for c in cabins}}

    with st.expander("Agregar una pausa", expanded=False):
        with st.form("form_nuevo_buffer"):
            label = st.text_input("Nombre de la pausa", value="Almuerzo")
            cabin_id = st.selectbox("Aplicar a", list(cabin_names), format_func=cabin_names.get, key="new_pause_cabin")
            start_col, end_col = st.columns(2)
            with start_col:
                start = st.text_input("Hora inicial (HH:mm)", placeholder="HH:mm")
            with end_col:
                end = st.text_input("Hora final (HH:mm)", placeholder="HH:mm")
            submitted = st.form_submit_button(
                "Agregar pausa", type="primary",
            )
        if submitted:
            try:
                create_buffer({"etiqueta": label, "inicio_hora": start, "fin_hora": end, "cabina_id": cabin_id})
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.success("Pausa agregada.")
                st.rerun()

    buffers = configuracion_repository.list_buffers()
    if not buffers:
        st.info("Todavía no hay pausas guardadas.")
        return

    st.markdown("**Pausas registradas**")
    for buffer in buffers:
        with st.expander(
            f"{buffer['etiqueta']} · {cabin_names.get(buffer.get('cabina_id'), 'Cabina')} · {buffer['inicio_hora']}–{buffer['fin_hora']}",
            expanded=False,
        ):
            form_key = f"form_buffer_{buffer['id']}"
            with st.form(form_key):
                label = st.text_input(
                    "Etiqueta", value=buffer["etiqueta"], key=f"buffer_label_{buffer['id']}"
                )
                cabin_id = st.selectbox(
                    "Aplicar a", list(cabin_names),
                    index=list(cabin_names).index(buffer.get("cabina_id")),
                    format_func=cabin_names.get, key=f"pause_cabin_{buffer['id']}",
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
                )
            delete_col, _ = st.columns([1, 4])
            with delete_col:
                delete = st.button(
                    "Eliminar", key=f"delete_buffer_{buffer['id']}",
                )

            if save:
                try:
                    update_buffer(
                        buffer["id"],
                        {"etiqueta": label, "inicio_hora": start, "fin_hora": end, "cabina_id": cabin_id},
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
