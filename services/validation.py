"""Validaciones de entrada para el módulo de configuración."""

from __future__ import annotations

import math
import re
from datetime import datetime


class ValidationError(ValueError):
    """Error de validación que puede mostrarse directamente en la interfaz."""


def parse_optional_number(
    raw_value: object,
    field_label: str,
    *,
    minimum: float | None = None,
    strictly_greater_than: float | None = None,
    integer: bool = False,
) -> float | int | None:
    """Interpreta un valor numérico vacío como None, sin introducir valores por defecto."""
    if raw_value is None:
        return None
    raw = str(raw_value).strip()
    if not raw:
        return None

    normalized = raw.replace(" ", "")
    if "," in normalized and "." not in normalized:
        normalized = normalized.replace(",", ".")
    try:
        number = float(normalized)
    except ValueError as exc:
        raise ValidationError(f"{field_label}: escribe un número válido.") from exc

    if not math.isfinite(number):
        raise ValidationError(f"{field_label}: el valor debe ser finito.")
    if minimum is not None and number < minimum:
        raise ValidationError(f"{field_label}: el valor mínimo permitido es {minimum}.")
    if strictly_greater_than is not None and number <= strictly_greater_than:
        raise ValidationError(
            f"{field_label}: el valor debe ser mayor que {strictly_greater_than}."
        )
    if integer:
        if not number.is_integer():
            raise ValidationError(f"{field_label}: debe ser un número entero.")
        return int(number)
    return number


def validate_clock_time(raw_value: object, field_label: str) -> str | None:
    """Valida y normaliza una hora de reloj en formato estricto HH:mm."""
    if raw_value is None or not str(raw_value).strip():
        return None
    raw = str(raw_value).strip()
    if not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", raw):
        raise ValidationError(f"{field_label}: utiliza el formato HH:mm, por ejemplo 08:30.")
    # La expresión regular ya restringe el formato; strptime añade una comprobación explícita.
    return datetime.strptime(raw, "%H:%M").strftime("%H:%M")


def clock_to_minutes(clock_value: str) -> int:
    """Convierte HH:mm en minutos desde medianoche."""
    hour, minute = (int(part) for part in clock_value.split(":"))
    return hour * 60 + minute


def validate_working_hours(apertura: str | None, cierre: str | None) -> None:
    """Valida el horario general cuando ambos extremos están definidos."""
    if apertura is not None and cierre is not None:
        if clock_to_minutes(cierre) <= clock_to_minutes(apertura):
            raise ValidationError("La hora de cierre debe ser posterior a la hora de apertura.")


def validate_buffer_interval(
    inicio: str,
    fin: str,
    apertura: str | None,
    cierre: str | None,
) -> None:
    """Valida duración positiva y pertenencia al horario general cuando está definido."""
    start_minute = clock_to_minutes(inicio)
    end_minute = clock_to_minutes(fin)
    if end_minute <= start_minute:
        raise ValidationError("La hora final del buffer debe ser posterior a la inicial.")
    if apertura is not None and start_minute < clock_to_minutes(apertura):
        raise ValidationError("El buffer no puede comenzar antes de la apertura.")
    if cierre is not None and end_minute > clock_to_minutes(cierre):
        raise ValidationError("El buffer no puede terminar después del cierre.")
