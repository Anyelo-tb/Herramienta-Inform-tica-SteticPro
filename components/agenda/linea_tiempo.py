"""Vista de la agenda por cabina y recurso compartido."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo
from html import escape
from typing import Any

import streamlit as st

from services.agenda_service import cancel_appointment, minute_offset_to_clock


def _procedure_map(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(item["id"]): item for item in snapshot.get("procedures", [])}


def _cabin_map(snapshot: dict[str, Any]) -> dict[int, dict[str, Any]]:
    return {int(item["id"]): item for item in snapshot.get("cabins", [])}


def _appointment_event(
    appointment: dict[str, Any],
    procedures: dict[int, dict[str, Any]],
    opening: str,
) -> dict[str, Any]:
    procedure = procedures.get(int(appointment["procedimiento_id"]), {})
    start = int(appointment["s_n"])
    end = start + int(appointment["delta_reservado"])
    return {
        "kind": "appointment",
        "start": start,
        "end": end,
        "appointment": appointment,
        "procedure": procedure,
        "start_clock": minute_offset_to_clock(start, opening),
        "end_clock": minute_offset_to_clock(end, opening),
    }


def _render_appointment_card(
    event: dict[str, Any], *, allow_cancel: bool, requested_day: date
) -> None:
    appointment = event["appointment"]
    procedure = event["procedure"]
    state = appointment["estado"]
    details, action = st.columns([5, 1])
    with details:
        status = " · Cancelada" if state == "cancelada" else ""
        st.html(
            f'<article id="cita-{int(appointment["id"])}" class="cita-recepcion" tabindex="-1">'
            f'<time title="{event["start_clock"]}–{event["end_clock"]}">{event["start_clock"]}</time><div>'
            f'<strong>{escape(appointment["cliente_nombre"])}</strong>'
            f'<p>{escape(procedure.get("nombre", "Procedimiento histórico"))}</p>'
            f'<p>Teléfono: {escape(appointment.get("cliente_telefono") or "Sin registrar")}</p>'
            f'<small>Cita #{appointment["numero_dia"]} · Cabina {appointment["c_n"]}{status}</small>'
            '</div></article>'
        )
    with action:
        if state == "confirmada":
            if st.button(
                "Cancelar cita", key=f"cancel_appointment_{appointment['id']}",
                disabled=not allow_cancel, use_container_width=True,
                help="Cancela la cita y libera su horario. Disponible solo en jornadas abiertas.",
            ):
                try:
                    cancel_appointment(int(appointment["id"]))
                    st.session_state["agenda_cancel_message"] = (
                        f"La cita #{appointment['numero_dia']} fue cancelada y su bloque quedó disponible."
                    )
                    st.rerun()
                except ValueError as exc:
                    st.error(str(exc))


def render_agenda_timeline(
    *,
    requested_day: date,
    agenda: dict[str, Any],
) -> None:
    """Dibuja tres calendarios de cabina y el calendario global de láser."""
    from components.agenda.rejilla import render_rejilla
    parameters = (agenda.get("snapshot") or {}).get("parameters") or {}
    opening = parameters.get("apertura")
    closing = parameters.get("cierre")
    if not opening or not closing:
        st.info("Completa el horario del centro para ver el cronograma.")
        return
    from services.escena_service import construir_payload_escena

    p = construir_payload_escena(agenda, modo="agenda")
    if not p["cabinas"]:
        p["cabinas"] = [{"id": i, "nombre": f"Cabina {i}"} for i in range(1, 4)]
    render_rejilla(p)
    citas = agenda["appointments"]
    with st.container(border=True, key="section_agenda_appointments"):
        title = "Citas de hoy" if requested_day == datetime.now(ZoneInfo("America/Bogota")).date() else "Citas del día"
        st.subheader(title)
        confirmed = sum(cita["estado"] == "confirmada" for cita in citas)
        st.caption(f"{confirmed} citas confirmadas")
        message = st.session_state.pop("agenda_cancel_message", None)
        if message:
            st.success(message)
        if not citas:
            st.write("Las citas de esta fecha aparecerán aquí al agendarlas.")
        allow_cancel = (agenda.get("jornada") or {}).get("estado") == "abierta"
        if citas:
            st.caption("Cancelar una cita libera su horario. Esta acción no se puede deshacer desde Agenda.")
        for cita in citas:
            _render_appointment_card(
                _appointment_event(cita, _procedure_map(agenda["snapshot"]), p["reloj_apertura"]),
                allow_cancel=allow_cancel, requested_day=requested_day,
            )
