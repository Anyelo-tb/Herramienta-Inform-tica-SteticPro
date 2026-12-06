"""Cronograma temporal de reservas por cabina y máquina láser."""
from html import escape
from pathlib import Path

import streamlit as st

from services.agenda_service import minute_offset_to_clock


def posicion(inicio, fin, total):
    return 100 * inicio / total, 100 * (fin - inicio) / total


def _resource_events(payload, cabin_id):
    events = []
    for appointment in payload["citas"]:
        matches = appointment["usa_maquina"] if cabin_id is None else appointment["cabina"] == cabin_id
        if appointment["estado"] != "cancelada" and matches:
            style = "laser" if cabin_id is None else "cita"
            events.append((appointment, appointment["procedimiento"], style))
    if cabin_id is not None:
        events.extend((pause, pause["etiqueta"], "pausa") for pause in payload["pausas"] if pause.get("cabina") in (None, cabin_id))
    proposal = payload.get("propuesta")
    if proposal:
        candidates = [(proposal, "Horario sugerido")]
        candidates.extend((option, f'Opción {option["indice"] + 1}') for option in proposal.get("alternativas", []))
        for candidate, label in candidates:
            matches = proposal["usa_maquina"] if cabin_id is None else candidate["cabina"] == cabin_id
            if matches:
                events.append((candidate, label, "propuesta"))
    return sorted(events, key=lambda item: (item[0]["inicio"], item[0]["fin"]))


def render_rejilla(p):
    total = p["cierre_min"]
    if not total:
        st.caption("Completa el horario del centro para ver el cronograma.")
        return

    def hora(minute):
        return minute_offset_to_clock(int(minute), p["reloj_apertura"])

    height = max(420, int(total * 1.5))
    opening_minute = int(p["reloj_apertura"][:2]) * 60 + int(p["reloj_apertura"][3:])
    first_tick = (-opening_minute) % 30
    ticks = sorted(set(range(first_tick, total + 1, 30)) | {0, total})
    hour_labels = ''.join(
        f'<time class="hour-label" style="top:{100 * tick / total}%">{escape(hora(tick))}</time>'
        for tick in ticks
    )
    lines = ''.join(
        f'<span class="hour-line" style="top:{100 * tick / total}%" aria-hidden="true"></span>'
        for tick in ticks
    )
    columns = [
        '<div class="time-column"><div class="timeline-heading">Hora</div>'
        f'<div class="time-axis" style="height:{height}px">{hour_labels}</div></div>'
    ]
    resources = [(cabin["id"], cabin["nombre"]) for cabin in p["cabinas"]]
    resources.append((None, "Máquina láser"))

    for cabin_id, name in resources:
        events = _resource_events(p, cabin_id)
        count = sum(style in ("cita", "laser") for _, _, style in events)
        count_label = f'{count} cita' if count == 1 else f'{count} citas'
        blocks = []
        for event, label, style in events:
            start = escape(hora(event["inicio"]))
            end = escape(hora(event["fin"]))
            safe_label = escape(label)
            full_label = escape(f'{hora(event["inicio"])}–{hora(event["fin"])} · {label}', quote=True)
            top, duration = posicion(event["inicio"], event["fin"], total)
            block_body = f'<time>{start}–{end}</time><strong>{safe_label}</strong>'
            attributes = f'title="{full_label}" class="bloque {style}" style="top:{top}%;height:{duration}%"'
            target = f'#cita-{int(event["id"])}' if "id" in event else None
            if target and (event["fin"] - event["inicio"]) * height / total >= 44:
                blocks.append(f'<a href="{target}" aria-label="{full_label}" {attributes}>{block_body}</a>')
            else:
                blocks.append(f'<div tabindex="0" role="img" aria-label="{full_label}" {attributes}>{block_body}</div>')

        columns.append(
            f'<div class="resource-column"><div class="timeline-heading"><strong>{escape(name)}</strong>'
            f'<span>{count_label}</span></div><div class="pista" style="height:{height}px">'
            + lines + ''.join(blocks) + '</div></div>'
        )
    css = (Path(__file__).resolve().parents[2] / "static/agenda.css").read_text()
    st.html(
        '<style>' + css + '</style><div class="schedule-toolbar">'
        f'<span class="schedule-range">{escape(hora(0))} — {escape(hora(total))}</span>'
        '<div class="schedule-legend"><span>Citas</span><span class="legend-machine">Láser</span>'
        '<span class="legend-pause">Pausas</span></div></div>'
        '<div class="timeline-scroll" role="region" aria-label="Cronograma de cabinas y máquina láser" tabindex="0">'
        f'<div class="rejilla" style="--resource-count:{len(resources)};min-width:{68 + 140 * len(resources)}px">'
        + ''.join(columns) + '</div></div>'
    )
