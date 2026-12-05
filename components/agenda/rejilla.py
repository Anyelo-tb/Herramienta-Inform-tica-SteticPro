from html import escape
from pathlib import Path
import streamlit as st
from services.agenda_service import minute_offset_to_clock


def posicion(inicio, fin, total):
    return 100 * inicio / total, 100 * (fin - inicio) / total


def render_rejilla(p):
    total = p["cierre_min"]
    if not total:
        st.caption("Completa el horario del centro para ver la rejilla.")
        return
    hora = lambda m: minute_offset_to_clock(int(m), p["reloj_apertura"])
    alto = max(320, int(total * 1.4))
    cols = []
    def bloque(c, texto, estilo):
        top, height = posicion(c["inicio"], c["fin"], total)
        label = escape(f"{hora(c['inicio'])}–{hora(c['fin'])} · {texto}")
        if "id" in c and (c["fin"] - c["inicio"]) * alto / total >= 44:
            return f'<a href="#cita-{int(c["id"])}" title="{label}" aria-label="{label}" class="bloque {estilo}" style="top:{top}%;height:{height}%">{label}</a>'
        return f'<div title="{label}" class="bloque {estilo}" style="top:{top}%;height:{height}%">{label}</div>'
    for i, nombre in enumerate(["Hora", *(c["nombre"] for c in p["cabinas"]), "Máquina láser"]):
        blocks = []
        if i == 0:
            for m in range(0,total,60):
                blocks.append(f'<span style="position:absolute;top:{100*m/total}%">{hora(m)}</span>')
        else:
            if i < 4:
                blocks.extend(bloque(c,c["etiqueta"],"pausa") for c in p["pausas"])
            for c in p["citas"]:
                if c["estado"] != "cancelada" and (c["cabina"] == i or i == 4 and c["usa_maquina"]):
                    blocks.append(bloque(c,c["procedimiento"],"laser" if i==4 else ""))
            for alt in (p.get("propuesta") or {}).get("alternativas", []):
                if alt["cabina"] == i or i == 4 and p["propuesta"]["usa_maquina"]:
                    blocks.append(bloque(alt,f"Opción {alt['indice']+1}","propuesta"))
            c=p.get("propuesta")
            if c and (c["cabina"]==i or i==4 and c["usa_maquina"]):
                blocks.append(bloque(c,"Propuesta","propuesta"))
        cols.append(f'<div><strong>{escape(nombre)}</strong><div class="pista" style="height:{alto}px">{"".join(blocks)}</div></div>')
    resources = []
    for cabin in p["cabinas"]:
        events = [(c, c["procedimiento"]) for c in p["citas"]
                  if c["estado"] != "cancelada" and c["cabina"] == cabin["id"]]
        events.extend((b, b["etiqueta"]) for b in p["pausas"])
        rows = []
        for event, label in sorted(events, key=lambda pair: pair[0]["inicio"]):
            text = escape(f'{hora(event["inicio"])}–{hora(event["fin"])} · {label}')
            content = f'<a href="#cita-{int(event["id"])}">{text}</a>' if "id" in event else f'<p>{text}</p>'
            rows.append(f'<li>{content}</li>')
        resources.append(f'<section><h4>{escape(cabin["nombre"])}</h4><ul>{"".join(rows) or "<li>Sin bloques programados</li>"}</ul></section>')
    machine_rows = [f'<li>{escape(hora(c["inicio"]))}–{escape(hora(c["fin"]))} · {escape(c["procedimiento"])}</li>'
                    for c in sorted(p["citas"], key=lambda c: c["inicio"])
                    if c["estado"] != "cancelada" and c["usa_maquina"]]
    resources.append('<section><h4>Máquina láser</h4><ul>' + (''.join(machine_rows) or '<li>Sin bloques programados</li>') + '</ul></section>')
    css = (Path(__file__).resolve().parents[2] / "static/agenda.css").read_text()
    st.html('<style>' + css + '</style><div class="rejilla">' + ''.join(cols) + '</div>'
            '<details class="agenda-lista" open><summary>Horarios por recurso</summary>' + ''.join(resources) + '</details>')
