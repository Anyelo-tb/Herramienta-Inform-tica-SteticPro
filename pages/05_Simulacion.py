"""Simulación simplificada de agendas para jornadas cerradas."""

from __future__ import annotations

from datetime import date

import streamlit as st
from components.ui import configure_page, render_page_header
from components.lenguaje import termino, pendiente

from database.connection import initialize_database
from database.seed import seed_initial_data
from services.evaluacion_service import list_closed_jornadas
from services.simulacion_service import (
    SimulationValidationError,
    list_simulations_for_day,
    run_simulation_for_day,
)


configure_page("Escenarios")
initialize_database()
seed_initial_data()


def _metric(value: float | int | None) -> str:
    if value is None:
        return "No calculable"
    return f"{float(value):,.2f} min".replace(",", "X").replace(".", ",").replace("X", ".")


def _parse_integer(raw: str, label: str, *, positive: bool = False) -> int:
    try:
        parsed = int(raw.strip())
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label}: introduce un número entero.") from exc
    if positive and parsed <= 0:
        raise ValueError(f"{label}: debe ser mayor que cero.")
    return parsed


render_page_header("Escenarios")
st.caption("Compara distintas formas de organizar las citas de una misma jornada.")

closed_days = [item for item in list_closed_jornadas() if item.get("evaluacion_id") is not None]
if not closed_days:
    st.info("Necesitas una jornada cerrada y evaluada para ejecutar la simulación.")
    st.page_link("pages/04_Evaluacion.py", label="Ir a Evaluación", icon=":material/insights:")
    st.stop()

options = [item["fecha"] for item in closed_days]
selected_iso = st.selectbox(
    "Jornada cerrada y evaluada",
    options,
    format_func=lambda value: date.fromisoformat(value).strftime("%d/%m/%Y"),
)
selected_day = date.fromisoformat(selected_iso)

st.subheader("Configurar corrida")
st.markdown(
    "Define cuántas órdenes aleatorias deseas probar y una seed entera. "
    "No se seleccionan valores automáticamente: la misma seed y los mismos insumos "
    "producen el mismo resultado."
)
with st.form("simulation_run_form"):
    replicas_text = st.text_input(
        "Número de réplicas",
        value="",
        placeholder="Introduce cuántas agendas deseas probar",
        help="Cada réplica permuta el orden de solicitudes y reconstruye la agenda con Best-Fit y Least-Loaded.",
    )
    seed_text = st.text_input(
        "Seed (semilla aleatoria)",
        value="",
        placeholder="Introduce un número entero",
        help="Permite repetir exactamente la misma corrida con los mismos datos.",
    )
    submitted = st.form_submit_button("Ejecutar simulación", type="primary")

if submitted:
    try:
        n_replicas = _parse_integer(replicas_text, "Número de réplicas", positive=True)
        seed = _parse_integer(seed_text, "Seed")
        with st.spinner("Construyendo y ejecutando agendas alternativas..."):
            run_simulation_for_day(
                selected_day,
                n_replicas=n_replicas,
                seed=seed,
            )
        st.success("La simulación terminó y se guardó su resumen.")
        st.rerun()
    except (ValueError, SimulationValidationError) as exc:
        st.error(str(exc))

runs = list_simulations_for_day(selected_day)
if not runs:
    st.info("Esta jornada todavía no tiene corridas de simulación guardadas.")
    st.stop()

st.divider()
st.subheader("Resultados de la simulación")
run_ids = [item["id"] for item in runs]
selected_run_id = st.selectbox(
    "Corrida consultada",
    run_ids,
    format_func=lambda run_id: next(
        f"Corrida #{item['id']} · seed {item['seed']} · {item['n_replicas']} réplicas · {item['creada_en']}"
        for item in runs if item["id"] == run_id
    ),
)
run = next(item for item in runs if item["id"] == selected_run_id)
summary = run["summary"]

st.markdown(
    f"**Jornada:** {selected_day.strftime('%d/%m/%Y')} · "
    f"**Seed:** {run['seed']} · **Réplicas solicitadas:** {run['n_replicas']} · "
    f"**Pesos:** {run['inputs']['weights']}"
)

completed = int(run["replicas_completas"])
incomplete = int(run["replicas_incompletas"])
col1, col2, col3 = st.columns(3)
col1.metric("Réplicas completas", completed)
col2.metric("Réplicas incompletas", incomplete)
col3.metric("Total ejecutado", int(run["n_replicas"]))

if incomplete:
    st.warning(
        f"En {incomplete} réplica(s) no fue posible ubicar todas las citas. "
        "Esas réplicas se contabilizan, pero no se incluyen en el promedio de H."
    )
    unplaced = summary.get("unplaced_appointment_counts") or []
    if unplaced:
        st.caption(
            "Citas que quedaron sin ubicar (número de réplicas afectadas): "
            + "; ".join(f"cita #{item[0]}: {item[1]}" for item in unplaced)
        )

real = summary["real"]
planned = summary["planned_reproduced"]
random_average = summary.get("random_order_average")
if random_average and real["z_total"] is not None and random_average["z_total"] is not None:
    comparacion = "menor que" if real["z_total"] < random_average["z_total"] else "igual a" if real["z_total"] == random_average["z_total"] else "mayor que"
    st.write(f"El puntaje real fue {_metric(real['z_total'])}, {comparacion} el promedio de los otros órdenes ({_metric(random_average['z_total'])}). Un puntaje menor es mejor.")
rows = [
    {
        "Componente": termino("Z1"),
        "Real (R)": _metric(real["z1_waiting_minutes"]),
        "Planeado reproducido (P)": _metric(planned["z1_waiting_minutes"]),
        "Heurística aleatoria (H · promedio)": _metric(
            random_average["z1_waiting_minutes"] if random_average else None
        ),
    },
    {
        "Componente": termino("Z2"),
        "Real (R)": _metric(real["z2_overtime_minutes"]),
        "Planeado reproducido (P)": _metric(planned["z2_overtime_minutes"]),
        "Heurística aleatoria (H · promedio)": _metric(
            random_average["z2_overtime_minutes"] if random_average else None
        ),
    },
    {
        "Componente": termino("Z3"),
        "Real (R)": _metric(real["z3_idle_minutes"]),
        "Planeado reproducido (P)": _metric(planned["z3_idle_minutes"]),
        "Heurística aleatoria (H · promedio)": _metric(
            random_average["z3_idle_minutes"] if random_average else None
        ),
    },
    {
        "Componente": termino("Z"),
        "Real (R)": _metric(real["z_total"]),
        "Planeado reproducido (P)": _metric(planned["z_total"]),
        "Heurística aleatoria (H · promedio)": _metric(
            random_average["z_total"] if random_average else None
        ),
    },
]
st.dataframe(rows, use_container_width=True, hide_index=True)

st.markdown(
    "**R** utiliza los tiempos realmente registrados. **P** vuelve a ejecutar la agenda "
    "original con los desfases y duraciones observados. **H** muestra el promedio de las "
    "réplicas completas: en cada una se cambia el orden de solicitudes y se vuelve a "
    "aplicar la misma heurística."
)
st.caption(
    "Números aleatorios comunes: cada cita conserva su desfase de puntualidad y duración "
    "real observados. Los no-show y las cancelaciones por tolerancia permanecen cancelados. "
    "Las cancelaciones previas no participan en la reprogramación."
)

with st.expander("Detalle técnico"):
    st.json(run["inputs"])
    st.caption(
        "Se conserva la seed, los parámetros de los ajustes guardados, los datos de ejecución, "
        "los pesos y el resumen. No se guardan los resultados individuales de cada réplica."
    )

if completed == 0:
    st.warning(
        "Ninguna réplica logró ubicar todas las citas. Se conserva el resultado R y P, "
        "pero no hay promedio H disponible."
    )
