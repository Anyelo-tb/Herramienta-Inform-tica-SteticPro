from runpy import run_path
from pathlib import Path
import pytest
from database.connection import database_connection
from services.ejecucion_service import close_jornada, save_execution_times
from services.comparacion_politicas_service import comparar_jornada, listar_comparaciones
from services.export_politicas_service import excel_resultado, csv_resultado
from engine.models import Procedure, PlanningParameters, ScheduledAppointment, PreferredWindow
from engine.planner import recommend_slots


def test_policies_use_distinct_priorities_and_preserve_default():
    proc=Procedure(procedure_id=1,name='Prueba',mu_minutes=10,sigma_minutes=0,rho_minutes=0,requires_machine=False)
    params=PlanningParameters(horizon_minutes=60,k=0,delta_minutes=0,grid_minutes=5)
    busy=[ScheduledAppointment(appointment_id=1,procedure_id=1,start_minute=0,reserved_minutes=30,cabin_id=1,requires_machine=False)]
    expected={'best_fit':(1,30),'first_fit':(1,30),'earliest_fit':(2,0),'least_loaded':(2,0),'worst_fit':(2,0)}
    for policy,pair in expected.items():
        result=recommend_slots(procedure=proc,parameters=params,appointments=busy,policy=policy)
        assert (result.recommendation.cabin_id,result.recommendation.start_minute)==pair
    assert recommend_slots(procedure=proc,parameters=params,appointments=busy)==recommend_slots(procedure=proc,parameters=params,appointments=busy,policy='best_fit')
    result=recommend_slots(procedure=proc,parameters=params,appointments=[],preferred_window=PreferredWindow(20,40),reserved_minutes=15)
    assert result.recommendation.start_minute==20
    assert result.recommendation.end_minute==35


def test_comparison_persistence_exports_and_missing_window(database_path):
    helpers=run_path(str(Path(__file__).parent/'test_simulacion_service.py'))
    helpers['prepare_simulation_configuration'](database_path)
    cita,_=helpers['book_one'](database_path)
    save_execution_times(cita,arrival='08:02',start='08:05',finish='08:45',database_path=database_path)
    day=helpers['DAY']
    close_jornada(day,database_path)
    result=comparar_jornada(day,database_path)
    assert len(result['results'])==5
    assert result['real']['z1_waiting_minutes']==3
    assert all(r['metrics']['z1_waiting_minutes']==0 for r in result['results'])
    assert listar_comparaciones(day,database_path)[0]['resultado']['results']==result['results']
    assert excel_resultado(result).startswith(b'PK')
    assert b'First-Fit' in csv_resultado(result)
    again=comparar_jornada(day,database_path)
    assert again['results']==result['results']
    with database_connection(database_path) as connection:
        connection.execute("UPDATE citas SET registro_decision='{}' WHERE id=?",(cita,))
    with pytest.raises(ValueError,match='ventana horaria original'):
        comparar_jornada(day,database_path)


def test_incomplete_schedule_keeps_placements_without_metrics(database_path):
    helpers=run_path(str(Path(__file__).parent/'test_simulacion_service.py'))
    helpers['prepare_simulation_configuration'](database_path)
    first,_=helpers['book_one'](database_path)
    second,_=helpers['book_one'](database_path)
    from services.ejecucion_service import mark_no_show
    mark_no_show(first,database_path=database_path)
    mark_no_show(second,database_path=database_path)
    close_jornada(helpers['DAY'],database_path)
    with database_connection(database_path) as connection:
        connection.execute('UPDATE citas SET delta_reservado=540')
        # Two machine jobs of a full day cannot both fit.
        import json
        row=connection.execute('SELECT snapshot_json FROM jornadas').fetchone()
        snapshot=json.loads(row[0])
        for p in snapshot['procedures']:
            p['requiere_maquina']=True
        connection.execute('UPDATE jornadas SET snapshot_json=?',(json.dumps(snapshot),))
    result=comparar_jornada(helpers['DAY'],database_path)
    assert all(len(r['placements'])==1 and len(r['missing'])==1 and r['metrics'] is None for r in result['results'])
