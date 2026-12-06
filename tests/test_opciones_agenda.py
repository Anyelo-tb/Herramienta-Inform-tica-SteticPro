from types import SimpleNamespace

from components.agenda.opciones import opciones_para_mostrar
from engine.models import CandidateSlot


def slot(start, cabin=1):
    return CandidateSlot(start, start + 20, cabin, 0, 180, 160, 0)


def test_visual_alternatives_are_spaced_and_leave_engine_result_intact():
    options = tuple(slot(start) for start in range(120))
    result = SimpleNamespace(recommendation=options[0], options=options)
    shown = opciones_para_mostrar(result)
    assert [option.start_minute for option in shown] == [0, 30, 60, 90]
    assert shown[0] is result.recommendation
    assert result.options is options
    assert len(result.options) == 120


def test_another_cabin_is_useful_even_at_a_nearby_time():
    options = (slot(0), slot(1), slot(2, 2), slot(3, 2))
    result = SimpleNamespace(recommendation=options[0], options=options)
    assert opciones_para_mostrar(result) == [options[0], options[2]]
    assert opciones_para_mostrar(SimpleNamespace(recommendation=None)) == []


def test_configurable_count_preserves_the_original_recommendation():
    options = tuple(slot(start) for start in range(180))
    result = SimpleNamespace(recommendation=options[0], options=options)
    assert opciones_para_mostrar(result, 0) == [options[0]]
    assert len(opciones_para_mostrar(result, 5)) == 6
    assert opciones_para_mostrar(result, 5)[0] is result.recommendation
