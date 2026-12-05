from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st
from streamlit.components.v1 import declare_component

from services.agenda_service import get_day_agenda
from services.escena_service import construir_payload_escena, minutos

_component = declare_component("maqueta", path=str(Path(__file__).parent / "frontend"))


def render_maqueta(payload, modo, key):
    return _component(payload=payload, modo=modo, key=key, default=None)


def mostrar_centro(day, modo, *, agenda=None, propuesta=None, ejecuciones=None):
    now = datetime.now(ZoneInfo("America/Bogota"))
    payload = construir_payload_escena(agenda or get_day_agenda(day), modo=modo, propuesta=propuesta,
                                       ejecuciones=ejecuciones, ocultar_nombres=st.session_state.get("anonimo", False))
    payload["fecha"] = day.isoformat()
    if day == now.date() and payload["reloj_apertura"]:
        payload["minuto_actual"] = now.hour * 60 + now.minute - minutos(payload["reloj_apertura"])
    event = render_maqueta(payload, modo, f"{modo}-{day}")
    return payload, event
