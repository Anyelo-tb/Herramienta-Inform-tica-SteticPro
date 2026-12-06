import streamlit as st

TERMINOS = {
    "Δ": "Tiempo reservado", "ρ": "Alistamiento", "μ": "Duración habitual",
    "σ": "Variación", "k·σ": "Margen de seguridad", "k": "Factor de seguridad",
    "δ": "Limpieza de la máquina", "τ": "Espera máxima por retraso",
    "B": "Pausa del centro", "g": "Intervalo entre inicios",
    "snapshot": "Reglas de la jornada", "heurística": "Sugerencia",
    "Best-Fit": "Menos tiempo perdido", "Least-Loaded": "Cabina con menos carga",
    "Z": "Puntaje de la jornada", "Z1": "Espera de clientes",
    "Z2": "Tiempo extra servidores", "Z3": "Tiempo inactivo servidores",
    "recurso compartido": "Máquina láser",
}


def termino(simbolo):
    nombre = TERMINOS[simbolo]
    return f"{nombre} ({simbolo})" if st.session_state.get("tecnica") else nombre


def pendiente(texto):
    """Traduce al presentar los motivos que provienen de los servicios."""
    for simbolo in ("μ", "σ", "ρ", "δ", "τ", "grilla", "Grilla", "seguridad k"):
        if simbolo in texto:
            return termino({"grilla": "g", "Grilla": "g", "seguridad k": "k"}.get(simbolo, simbolo))
    return texto
