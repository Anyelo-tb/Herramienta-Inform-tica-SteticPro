"""Edición de cabinas y colaboradoras asignadas."""

from __future__ import annotations

import streamlit as st

from repositories import configuracion_repository
from services.configuracion_service import update_cabin
from services.validation import ValidationError


def render_cabins() -> None:
    st.subheader("Cabinas y colaboradoras")
    st.caption("Las tres cabinas son recursos fijos. El nombre de la colaboradora es informativo.")
    cabins = configuracion_repository.list_cabins()
    cols = st.columns(3)
    for index, cabin in enumerate(cabins):
        cabin_id = cabin["id"]
        with cols[index % 3]:
            with st.container(border=True):
                st.markdown(f"**Cabina {cabin_id}**")
                name = st.text_input(
                    "Nombre de cabina", value=cabin["nombre"], key=f"cabin_name_{cabin_id}"
                )
                staff = st.text_input(
                    "Colaboradora", value=cabin["colaboradora"] or "",
                    key=f"cabin_staff_{cabin_id}", placeholder="Sin asignar",
                )
                if st.button(
                    "Guardar", key=f"save_cabin_{cabin_id}",
                    disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                              and not st.session_state.get("confirm_snapshot_config_change", False)),
                ):
                    try:
                        update_cabin(cabin_id, name, staff)
                    except ValidationError as exc:
                        st.error(str(exc))
                    else:
                        st.success("Cabina actualizada.")
                        st.rerun()
