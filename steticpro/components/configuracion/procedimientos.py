"""CRUD de procedimientos y vista previa del bloque Δ."""

from __future__ import annotations

import math
from typing import Any

import streamlit as st

from repositories import configuracion_repository
from services.configuracion_service import create_procedure, delta_preview, update_procedure
from services.validation import ValidationError, parse_optional_number


def _text_or_blank(value: Any) -> str:
    return "" if value is None else str(value)


def _render_delta_preview(
    name: str,
    mu: str,
    sigma: str,
    rho: str,
    requires_machine: bool | None,
    parameters: dict[str, Any],
) -> None:
    if requires_machine is None:
        st.caption("Δ pendiente: define si el procedimiento requiere la máquina láser.")
        return
    try:
        preview = delta_preview(
            {
                "nombre": name,
                "mu": parse_optional_number(mu, "μ", strictly_greater_than=0),
                "sigma": parse_optional_number(sigma, "σ", minimum=0),
                "rho": parse_optional_number(rho, "ρ", minimum=0),
                "requiere_maquina": int(requires_machine),
            },
            parameters,
        )
    except ValidationError:
        preview = None
    if preview is None:
        st.caption("Δ pendiente: completa μ, σ, ρ, k y δ cuando el procedimiento use máquina.")
    else:
        grid = parameters.get("grilla_g")
        if grid is not None and grid > 0:
            rounded_block = math.ceil(preview / grid) * grid
            raw_col, rounded_col = st.columns(2)
            with raw_col:
                st.metric("Δ calculado", f"{preview:g} min")
            with rounded_col:
                st.metric("Bloque ajustado a grilla", f"{rounded_block:g} min")
        else:
            st.metric("Δ calculado", f"{preview:g} min")
            st.caption("El ajuste a la grilla se mostrará cuando g esté definido.")


def render_procedures() -> None:
    configuration = configuracion_repository.get_global_parameters()
    st.subheader("Procedimientos")
    st.caption(
        "Edita el catálogo, crea nuevos procedimientos o desactiva los que ya no se ofrecen. "
        "Los registros desactivados se conservan."
    )

    if "new_proc_form_version" not in st.session_state:
        st.session_state["new_proc_form_version"] = 0
    new_form_version = st.session_state["new_proc_form_version"]
    new_key = lambda field: f"new_proc_{field}_{new_form_version}"

    with st.expander("Agregar procedimiento", expanded=False):
        name = st.text_input("Nombre del procedimiento", key=new_key("nombre"))
        category = st.text_input("Categoría", key=new_key("categoria"))
        row_one = st.columns(3)
        with row_one[0]:
            mu = st.text_input(
                "Duración nominal μ (min)", placeholder="Obligatoria", key=new_key("mu")
            )
        with row_one[1]:
            sigma = st.text_input(
                "Desviación estándar σ (min)", placeholder="Sin definir", key=new_key("sigma")
            )
        with row_one[2]:
            rho = st.text_input(
                "Alistamiento y bioseguridad ρ (min)", placeholder="Sin definir", key=new_key("rho")
            )
        machine_choice = st.selectbox(
            "¿Requiere máquina láser?",
            options=["Sin definir", "Sí", "No"],
            index=0,
            key=new_key("machine"),
            help="Debes definirlo explícitamente para cada procedimiento nuevo.",
        )
        active = st.checkbox("Procedimiento activo", value=True, key=new_key("active"))
        _render_delta_preview(
            name, mu, sigma, rho,
            None if machine_choice == "Sin definir" else machine_choice == "Sí",
            configuration,
        )
        if st.button(
            "Crear procedimiento", type="primary", key=new_key("submit"),
            disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                      and not st.session_state.get("confirm_snapshot_config_change", False)),
        ):
            try:
                create_procedure(
                    {
                        "nombre": name,
                        "categoria": category,
                        "mu": mu,
                        "sigma": sigma,
                        "rho": rho,
                        "requiere_maquina": (
                            None if machine_choice == "Sin definir" else machine_choice == "Sí"
                        ),
                        "activo": active,
                    }
                )
            except ValidationError as exc:
                st.error(str(exc))
            else:
                st.success("Procedimiento creado.")
                st.session_state["new_proc_form_version"] = new_form_version + 1
                st.rerun()

    procedures = configuracion_repository.list_procedures()
    if not procedures:
        st.info("No hay procedimientos registrados.")
        return

    active_tab, inactive_tab = st.tabs(["Activos", "Inactivos"])
    for target_tab, active_state in ((active_tab, True), (inactive_tab, False)):
        with target_tab:
            filtered = [item for item in procedures if bool(item["activo"]) is active_state]
            if not filtered:
                st.info("No hay procedimientos en esta categoría.")
            for procedure in filtered:
                with st.expander(f"{procedure['nombre']} · {procedure['categoria']}"):
                    procedure_id = procedure["id"]
                    key_prefix = f"proc_{procedure_id}"
                    values = {
                        "nombre": _text_or_blank(procedure["nombre"]),
                        "categoria": _text_or_blank(procedure["categoria"]),
                        "mu": _text_or_blank(procedure["mu"]),
                        "sigma": _text_or_blank(procedure["sigma"]),
                        "rho": _text_or_blank(procedure["rho"]),
                    }
                    for field, value in values.items():
                        key = f"{key_prefix}_{field}"
                        if key not in st.session_state:
                            st.session_state[key] = value
                    machine_key = f"{key_prefix}_machine"
                    active_key = f"{key_prefix}_active"
                    if machine_key not in st.session_state:
                        st.session_state[machine_key] = bool(procedure["requiere_maquina"])
                    if active_key not in st.session_state:
                        st.session_state[active_key] = bool(procedure["activo"])

                    name = st.text_input("Nombre", key=f"{key_prefix}_nombre")
                    category = st.text_input("Categoría", key=f"{key_prefix}_categoria")
                    row_one = st.columns(3)
                    with row_one[0]:
                        mu = st.text_input("Duración nominal μ (min)", key=f"{key_prefix}_mu")
                    with row_one[1]:
                        sigma = st.text_input("Desviación estándar σ (min)", key=f"{key_prefix}_sigma")
                    with row_one[2]:
                        rho = st.text_input("Alistamiento y bioseguridad ρ (min)", key=f"{key_prefix}_rho")
                    flags = st.columns(2)
                    with flags[0]:
                        machine = st.checkbox("Requiere máquina láser", key=machine_key)
                    with flags[1]:
                        active = st.checkbox("Activo", key=active_key)

                    _render_delta_preview(name, mu, sigma, rho, machine, configuration)
                    if st.button(
                        "Guardar procedimiento", key=f"save_{procedure_id}",
                        disabled=(st.session_state.get("has_open_snapshot_journeys", False)
                                  and not st.session_state.get("confirm_snapshot_config_change", False)),
                    ):
                        try:
                            update_procedure(
                                procedure_id,
                                {
                                    "nombre": name,
                                    "categoria": category,
                                    "mu": mu,
                                    "sigma": sigma,
                                    "rho": rho,
                                    "requiere_maquina": machine,
                                    "activo": active,
                                },
                            )
                        except ValidationError as exc:
                            st.error(str(exc))
                        else:
                            st.success("Procedimiento actualizado.")
                            st.rerun()
