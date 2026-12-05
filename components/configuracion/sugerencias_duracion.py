"""Panel de estimaciones observadas de duración, con aplicación voluntaria."""

from __future__ import annotations

import streamlit as st

from services.duracion_service import (
    DurationSuggestionError,
    apply_duration_suggestion,
    get_duration_suggestions,
)


def _minutes(value: float | None) -> str:
    return "Sin datos" if value is None else f"{value:.2f} min".replace(".", ",")


def render_duration_suggestions() -> None:
    st.subheader("Sugerencias de duración habitual y variación a partir de duraciones reales")
    st.caption(
        "Se utilizan únicamente servicios atendidos de jornadas cerradas. "
        "Las sugerencias no cambian la configuración por sí solas."
    )
    suggestions = get_duration_suggestions()
    if not suggestions or not any(item["sample_size"] for item in suggestions):
        st.info(
            "Todavía no hay duraciones reales válidas de jornadas cerradas. "
            "Registra y cierra jornadas para obtener sugerencias."
        )
        return

    st.warning(
        "Aplicar una sugerencia modifica el procedimiento para jornadas nuevas. "
        "Cada jornada conserva sus ajustes."
    )
    for item in suggestions:
        with st.expander(f"{item['category']} · {item['name']} · n = {item['sample_size']}"):
            col1, col2, col3, col4 = st.columns(4)
            col1.metric("duración habitual configurada", _minutes(item["current_mu"]))
            col2.metric("duración habitual observada", _minutes(item["observed_mu"]))
            col3.metric("variación configurada", _minutes(item["current_sigma"]))
            col4.metric("variación observada", _minutes(item["observed_sigma"]))
            if item["sample_size"] == 1:
                st.caption(
                    "Con una observación se puede calcular la media, pero no una desviación "
                    "estándar muestral. Se requieren al menos dos servicios atendidos."
                )
            elif item["sample_size"] >= 2:
                st.caption(
                    f"variación observada: {item['sigma_method']}. Tamaño de muestra: {item['sample_size']}."
                )

            buttons = st.columns(2)
            with buttons[0]:
                if st.button(
                    "Aplicar duración habitual observada",
                    key=f"apply_mu_suggestion_{item['procedure_id']}",
                    disabled=item["observed_mu"] is None,
                ):
                    try:
                        applied = apply_duration_suggestion(int(item["procedure_id"]), "mu")
                        st.success(f"duración habitual actualizada a {_minutes(applied)} para jornadas nuevas.")
                        st.rerun()
                    except DurationSuggestionError as exc:
                        st.error(str(exc))
            with buttons[1]:
                if st.button(
                    "Aplicar variación observada",
                    key=f"apply_sigma_suggestion_{item['procedure_id']}",
                    disabled=item["observed_sigma"] is None,
                ):
                    try:
                        applied = apply_duration_suggestion(int(item["procedure_id"]), "sigma")
                        st.success(f"variación actualizada a {_minutes(applied)} para jornadas nuevas.")
                        st.rerun()
                    except DurationSuggestionError as exc:
                        st.error(str(exc))
