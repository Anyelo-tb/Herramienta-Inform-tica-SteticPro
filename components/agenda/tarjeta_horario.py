"""Presentación de horarios; no calcula ni ordena las asignaciones."""
from html import escape

import streamlit as st

from services.agenda_service import minute_offset_to_clock


def elegir_horario(key, index):
    st.session_state[key] = index


def render_tarjeta(slot, opening, *, title, selected, selection_key, index, recommended=False):
    start = escape(minute_offset_to_clock(slot.start_minute, opening))
    end = escape(minute_offset_to_clock(slot.end_minute, opening))
    description = '<p class="slot-origin">Resultado de la heurística constructiva</p>' if recommended else ''
    state = "selected" if selected else "available"
    kind = "recommended" if recommended else "alternative"
    with st.container(border=True, key=f"booking_slot_{kind}_{index}_{state}"):
        st.html(
            f'<article class="booking-slot {kind}"><h3>{escape(title)}</h3>{description}'
            f'<p class="slot-time"><time>{start}</time><span>–</span><time>{end}</time></p>'
            f'<div class="slot-facts"><span>Cabina {slot.cabin_id}</span>'
            f'<span>{slot.end_minute - slot.start_minute} min reservados</span></div>'
            + ('' if recommended else f'<p class="slot-slack">Sobrante del hueco: {slot.gap_slack_minutes} min</p>')
            + '</article>'
        )
        st.button(
            "Horario seleccionado" if selected else "Elegir horario sugerido" if recommended else "Elegir esta alternativa",
            key=f"booking_choose_{index}",
            type="primary" if recommended else "secondary",
            disabled=selected, use_container_width=True,
            on_click=elegir_horario, args=(selection_key, index),
        )
