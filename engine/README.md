# Motor matemático de SteticPro

El paquete `engine/` contiene lógica pura: recibe datos y parámetros y devuelve cálculos y resultados. No importa Streamlit, SQLite, módulos de persistencia, HTTP ni consulta el reloj del sistema.

## Convenciones

- El tiempo se expresa como minutos enteros desde la apertura (`t = 0`).
- Los intervalos ocupados se representan como `[inicio, fin)`: bloques contiguos pueden tocarse en un extremo sin solaparse.
- `Δ = ρ + μ + k·σ + m·δ`.
- La duración `Δ` se redondea **hacia arriba** al siguiente múltiplo de la grilla `g`.
- Los inicios candidatos son múltiplos de `g` desde la apertura.
- Best-Fit mide el sobrante del hueco de cabina; la máquina láser solo filtra factibilidad.
- El calendario de máquina reserva el bloque completo `Δ` de cada cita confirmada que la necesita.
- Las alternativas se ordenan por sobrante, carga de cabina, hora de inicio y número de cabina; se devuelve como máximo una opción por hora de inicio.
- Las entradas son inmutables y las funciones no modifican citas ya confirmadas.

## API inicial

- `calculate_reserved_block(procedure, parameters)` calcula y desglosa `Δ`.
- `recommend_slots(...)` devuelve la recomendación y todas las horas alternativas factibles sin repetir inicios.
- `suggest_next_available_days(...)` revisa explícitamente las fechas y calendarios entregados por el llamador; no consulta servicios externos ni el reloj del sistema.
- `calculate_objective(...)` calcula `Z1`, `Z2`, `Z3` y `Z` a partir de citas ejecutadas, horizonte y pesos explícitos. Las entradas y salidas son dataclasses inmutables y el motor no realiza conversiones de reloj ni persistencia.

Los parámetros incompletos se representan con `None`. El motor lanza `MissingPlanningParameters` en lugar de sustituirlos por valores supuestos. Para la función objetivo, si no hubo citas atendidas, `Z1` y `Z` son `None`; `Z2` y `Z3` siguen calculándose. Una cabina sin servicios aporta `F_c = 0` y `U_c = 0`.

## Pruebas

Ejecutar desde la raíz del repositorio:

```bash
python -m pytest engine/tests -q
```

Los valores numéricos de las pruebas están identificados como **solo de prueba** y no son valores de negocio.
