from html import escape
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
        if "id" in c:
            return f'<a href="#cita-{int(c["id"])}" title="{label}" aria-label="{label}" class="bloque {estilo}" style="top:{top}%;height:{height}%">{label}</a>'
        return f'<div tabindex="0" title="{label}" class="bloque {estilo}" style="top:{top}%;height:{height}%">{label}</div>'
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
    st.html('<style>.rejilla{display:grid;grid-template-columns:4em repeat(4,minmax(0,1fr));gap:3px;font-size:.78rem}.pista{position:relative;background:#faf8f4;border-top:1px solid #d7c8af}.bloque{position:absolute;background:#dce8de;width:100%;padding-inline:4px;overflow:hidden;border-left:2px solid #5e8c6a}.pausa{background:#e6dfd3}.laser{background:#dfebf1}.propuesta{background:#f7e6be;border:1px dashed #8f6a2a}.bloque{color:#302617!important;text-decoration:none!important}.bloque:focus{height:auto!important;z-index:2}</style><div class="rejilla">'+''.join(cols)+'</div>')
