"""Construye la comparación a partir de una jornada cerrada."""
import json

from database.connection import database_connection
from engine.policy_comparison import compare
from repositories import ejecucion_repository, evaluacion_repository, politicas_repository
from services.simulacion_service import build_simulation_inputs, SimulationValidationError
from services.validation import clock_to_minutes, validate_clock_time


def comparar_jornada(day, database_path=None):
    with database_connection(database_path) as connection:
        connection.execute('BEGIN IMMEDIATE')
        jornada = ejecucion_repository.get_jornada(connection, day)
        if not jornada or jornada['estado'] != 'cerrada':
            raise SimulationValidationError('Selecciona una jornada cerrada.')
        evaluation = evaluacion_repository.get_evaluation_by_jornada_id(connection, int(jornada['id']))
        if not evaluation:
            raise SimulationValidationError('La jornada necesita una evaluación guardada.')
        snapshot = json.loads(jornada['snapshot_json'])
        records = sorted(ejecucion_repository.list_day_executions(connection, day), key=lambda x: x['cita_id'])
        weights = evaluation.get('inputs', {}).get('weights') or {k: evaluation[k] for k in ('w1', 'w2', 'w3')}
        _, tolerance, weight_obj, parameters, procedures, buffers, observations, inputs = build_simulation_inputs(snapshot, records, weights_values=weights)
        opening = clock_to_minutes(snapshot['parameters']['apertura'])
        windows = {}
        for record in records:
            if record['estado_final'] == 'cancelada_previa':
                continue
            try:
                window = json.loads(record['registro_decision'])['preferred_window']
                if not isinstance(window, dict) or not {'desde', 'hasta'} <= window.keys():
                    raise ValueError()
                windows[record['cita_id']] = tuple(clock_to_minutes(validate_clock_time(window[key], key)) - opening if window[key] else None for key in ('desde', 'hasta'))
            except (KeyError, TypeError, ValueError):
                raise SimulationValidationError(f"Falta la ventana horaria original de la cita #{record['numero_dia']}.")
        result = compare(observations, windows, procedures=procedures, parameters=parameters,
                         buffers=buffers, tolerance=tolerance, weights=weight_obj)
        result['appointment_numbers'] = {str(r['cita_id']): r['numero_dia'] for r in records}
        result['opening'] = snapshot['parameters']['apertura']
        result['date'] = day.isoformat()
        result['horizon'] = parameters.horizon_minutes
        result['buffers'] = inputs['buffers']
        result['procedures'] = {str(p['id']): p['nombre'] for p in snapshot.get('procedures', [])}
        result['weights'] = weights
        result['real'] = dict(z1_waiting_minutes=evaluation['z1'], z2_overtime_minutes=evaluation['z2'],
                              z3_idle_minutes=evaluation['z3'], z_total=evaluation['z_total'])
        inputs['windows'] = windows
        inputs['order'] = [o.appointment_id for o in observations]
        result['id'] = politicas_repository.guardar(connection, jornada['id'], result, inputs)
        return result


def listar_comparaciones(day, database_path=None):
    with database_connection(database_path) as connection:
        runs = politicas_repository.listar(connection, day)
        records = ejecucion_repository.list_day_executions(connection, day)
        numbers = {str(r["cita_id"]): r["numero_dia"] for r in records}
        for run in runs:
            run["resultado"].setdefault("appointment_numbers", numbers)
        return runs
