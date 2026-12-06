"""Selección visual de alternativas a partir del resultado intacto del motor."""


def opciones_para_mostrar(result, cantidad=3):
    """Conserva la recomendación y ofrece la cantidad solicitada de alternativas.

    Recorre el orden original sin modificarlo. En la misma cabina, evita mostrar
    inicios separados por menos de 30 minutos de otra opción ya presentada.
    """
    if result.recommendation is None:
        return []
    shown = [result.recommendation]
    if cantidad <= 0:
        return shown
    for candidate in result.options[1:]:
        if all(
            candidate.cabin_id != option.cabin_id
            or abs(candidate.start_minute - option.start_minute) >= 30
            for option in shown
        ):
            shown.append(candidate)
            if len(shown) == cantidad + 1:
                break
    return shown
