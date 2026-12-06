"""Recordatorios manuales de citas para el personal de recepción."""
from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from services.ejecucion_service import get_day_execution
from services.recepcion_service import build_client_reminders


def _rows(reminders):
    return [
        {
            "Cliente": item["appointment"]["cliente_nombre"],
            "Teléfono": item["appointment"].get("cliente_telefono") or "Sin teléfono registrado",
            "Hora de cita": item["scheduled_at"].strftime("%H:%M"),
            "Avisar desde": item["remind_at"].strftime("%H:%M"),
            "Cabina": item["appointment"]["c_n"],
        }
        for item in reminders
    ]


@st.fragment(run_every="60s")
def render_client_reminders():
    now = datetime.now(ZoneInfo("America/Bogota"))
    reminders = build_client_reminders(get_day_execution(now.date()), now)
    with st.container(border=True, key="section_client_reminders"):
        st.subheader("Recordatorios a clientes")
        st.write("Recuerda avisarle a cada cliente **dos horas antes de su cita**.")
        if reminders["due"]:
            count = len(reminders["due"])
            label = "cita próxima" if count == 1 else "citas próximas"
            st.warning(f"{count} {label}. Revisa estos contactos y avisa si aún no lo has hecho.")
            st.dataframe(_rows(reminders["due"]), hide_index=True, use_container_width=True)
        else:
            st.info("No hay citas pendientes de llegada dentro de las próximas dos horas.")
        if reminders["upcoming"]:
            with st.expander(f"Próximos avisos de hoy · {len(reminders['upcoming'])}"):
                st.dataframe(_rows(reminders["upcoming"]), hide_index=True, use_container_width=True)
        st.caption(f"Aviso manual al cliente · Actualizado a las {now:%H:%M} (Bogotá) · Se revisa cada minuto mientras esta página está abierta.")
