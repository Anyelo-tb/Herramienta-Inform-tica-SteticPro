# SteticPro

## Comparación de políticas de asignación

El módulo sustituye la pantalla Escenarios por una comparación de Best-Fit + Least-Loaded, First-Fit, Earliest-Fit, Least-Loaded y Worst-Fit. Selecciona una jornada cerrada y evaluada y pulsa **Comparar políticas**. Cada política procesa las mismas citas por ID de confirmación ascendente, con los tiempos reservados y ventanas aceptadas originales. Las cancelaciones previas se excluyen y se informa su cantidad. Las inasistencias y cancelaciones por tolerancia conservan su estado.

Se reutilizan el simulador de ejecución y la función objetivo con los pesos de la evaluación guardada. Las agendas incompletas muestran asignaciones y pendientes, y se excluyen de los gráficos de Z. La ejecución real se muestra como referencia independiente. Cada comparación conserva sus insumos y agendas en SQLite y puede descargarse en Excel o CSV. Los minutos de las asignaciones exportadas son relativos a la apertura.

Si falta `preferred_window` en el registro histórico de una cita, la comparación se bloquea. Una ventana con extremos explícitamente nulos significa ausencia de restricción. Una ventana desconocida debe recuperarse de una fuente original verificable antes de comparar esa jornada. El orden de confirmación representa el orden registrado disponible, pues no existe un registro separado del momento de solicitud.

El esquema SQLite es la versión 8. Incluye `comparaciones_politicas` y pausas configurables por cabina; las antiguas corridas de simulación se conservan para el historial. Este módulo no solicita semillas ni réplicas. Las pausas anteriores conservan su alcance de todo el centro. Para configurar almuerzos independientes, consulta **Pausas del centro** en [la guía de uso](GUIA_USUARIO.md).

Aplicación interna para programar citas y evaluar agendas de Punto Láser Center S.A.S.

## Estado actual

**Fases 0–6 completadas.** La aplicación local integra Configuración, motor de planeación, Agenda, Ejecución, Evaluación y Simulación.

**Fase 3 — Agenda integrada.** La aplicación integra Configuración, el motor de planeación puro y la pantalla Agenda. Agenda muestra la recomendación Best-Fit/Least-Loaded, alternativas factibles, vista previa, línea de tiempo de las tres cabinas y la máquina láser, confirmación y cancelación.

**Fase 4 — Ejecución real.** La pantalla Ejecución del día registra y corrige llegadas, inicios y fines reales; clasifica inasistencias y cancelaciones por tolerancia; detecta solapamientos reales como advertencias y permite cerrar o reabrir jornadas con confirmación.

**Fase 5 — Evaluación matemática.** El motor puro calcula `Z1` (espera promedio), `Z2` (tiempo extra promedio), `Z3` (inactividad promedio) y `Z` ponderado. La pantalla Evaluación muestra componentes crudos, contribuciones ponderadas, detalle por cita y por cabina, advertencias e insumos guardados para reproducibilidad.

Las jornadas congelan un snapshot JSON de parámetros, procedimientos, buffers y cabinas al confirmar la primera cita. Las confirmaciones revalidan la disponibilidad dentro de una transacción SQLite. La simulación simplificada compara R (real), P (agenda original reproducida) y H (promedio de agendas reconstruidas con órdenes aleatorios).

## Requisitos

- Python 3.11 a 3.15.
- Git, si se desea trabajar con el repositorio remoto.

## Instalación local

Desde la carpeta del proyecto:

### Windows (PowerShell)

```powershell
py -3.12 -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### macOS / Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

## Ejecutar la aplicación

```bash
streamlit run app.py
```

Streamlit mostrará la dirección local en la terminal y abrirá la aplicación en el navegador. La navegación lateral incluye Configuración, Agenda, Ejecución, Evaluación y Simulación.

## Ejecutar pruebas

```bash
python -m pytest
```

La suite incluye pruebas de configuración/base de datos y pruebas puras del motor en `engine/tests/`. Las fixtures numéricas del motor están marcadas como **solo de prueba**; no son parámetros aprobados del negocio. Las pruebas de base de datos usan una base temporal y no modifican la base de datos local de la aplicación.

## Base de datos

La primera ejecución crea `data/steticpro.sqlite3`. La carpeta `data/` está excluida de Git para evitar publicar bases de datos o información operativa.

Para utilizar otra ruta local, define `STETICPRO_DB_PATH` antes de iniciar la aplicación.

El esquema actual es la versión 6. Las migraciones agregan `bloques_buffer` (Fase 1), las tablas `clientes`, `jornadas` y `citas` (Fase 3), los registros `ejecuciones` y metadatos de cierre/reapertura (Fase 4), `evaluaciones_jornada` (Fase 5) y `corridas_simulacion` (Fase 6). Se aplican automáticamente sobre bases de fases anteriores.

Tablas:

- `parametros`: apertura, cierre, `k`, `δ`, `τ`, grilla y pesos. Los campos comienzan en `NULL`.
- `procedimientos`: catálogo inicial de la sección 5.2. Se precargan únicamente nombre, categoría, `μ` y el indicador de uso de máquina; `σ` y `ρ` permanecen en `NULL`.
- `cabinas`: cabinas 1, 2 y 3; el nombre de la colaboradora queda vacío.
- `bloques_buffer`: bloques de tiempo configurados por el usuario para el horario general. No se precargan buffers.
- `clientes`: nombre obligatorio y teléfono opcional.
- `jornadas`: fecha, estado y snapshot de configuración del día.
- `citas`: cliente, procedimiento, inicio relativo a la apertura, cabina, duración reservada, estado, origen y registro de decisión.
- `ejecuciones`: llegada, inicio y fin reales, estado final, notas y cabina asignada registrada para el servicio.
- `evaluaciones_jornada`: componentes `Z1`, `Z2`, `Z3`, total `Z`, pesos utilizados, advertencias, insumos y resultado detallado en JSON.
- `corridas_simulacion`: seed, réplicas solicitadas y completadas/incompletas, resumen R/P/H e insumos matemáticos para reproducir la corrida; no almacena resultados por réplica ni datos personales de clientes.

Los procedimientos se pueden editar, crear y desactivar. La desactivación conserva el registro; no se elimina físicamente del catálogo. En los procedimientos nuevos, el uso de la máquina debe definirse explícitamente.

## Reglas del módulo de configuración

- Los horarios se introducen en formato estricto `HH:mm` de 24 horas.
- El horario general admite apertura y cierre el mismo día; no se ha añadido soporte para jornadas que crucen medianoche.
- Los bloques buffer deben tener duración positiva, estar dentro del horario cuando ambos extremos están definidos y no cruzarse entre sí.
- Un cambio de apertura o cierre se rechaza si deja un buffer existente fuera del horario.
- Los parámetros numéricos vacíos se guardan como `NULL`; no se sustituyen por valores supuestos.
- Los valores numéricos aceptan punto o coma como separador decimal.
- `ρ` se configura por procedimiento. La vista previa de `Δ` aparece solo cuando están definidos todos sus componentes. Cuando `g` está definido, la pantalla muestra también el bloque ajustado hacia arriba al siguiente múltiplo de la grilla; la planeación efectiva se realiza desde el motor de la Fase 2.
- Los buffers tienen una configuración general común a todos los días; no se implementaron calendarios por día de la semana.
- Para agendar se requieren apertura, cierre, `k`, grilla `g`, `τ` (se congela para clasificar puntualidad durante la ejecución), `δ` cuando hay procedimientos activos con máquina, y `μ`, `σ`, `ρ` del procedimiento seleccionado.
- Para evaluar se requieren `τ` y los pesos `w1`, `w2`, `w3`.

## Decisiones de arquitectura

- Streamlit constituye la interfaz; no se incorpora una API separada en esta versión.
- SQLite se utiliza mediante la biblioteca estándar `sqlite3`.
- La lógica de persistencia está separada en `repositories/`; las validaciones y reglas de configuración viven en `services/`.
- `engine/` permanece separado de Streamlit y SQLite; recibe datos y parámetros y devuelve resultados deterministas.
- Los archivos de base de datos quedan fuera del repositorio Git.
- La referencia horaria de la aplicación es `America/Bogota`.

## Alcance y seguridad de datos

Esta versión está pensada para ejecución local en el computador de la sede. No subas a GitHub la base de datos real ni información identificable de clientes. El repositorio debería mantenerse privado si contiene documentación interna del negocio.

El despliegue en un servicio alojado no se configura en esta fase: antes de usar información operativa en la nube habrá que definir persistencia y acceso. GitHub es el repositorio del código, no el lugar donde se ejecuta la aplicación.


## Reglas del módulo Agenda (Fase 3)

- La fecha de la jornada se selecciona desde la interfaz; las horas de preferencia y de agenda se muestran en `HH:mm`.
- Una cita corresponde a un solo procedimiento. El cliente se registra con nombre obligatorio y teléfono opcional.
- La Agenda no permite buscar disponibilidad cuando faltan parámetros globales o del procedimiento seleccionado.
- Se muestra una recomendación y hasta el número de alternativas elegido por la colaboradora. El control de alternativas propone 3 como valor de interfaz indicado en la especificación; no es un parámetro matemático.
- Los días futuros solo se consultan cuando la colaboradora introduce explícitamente cuántos días desea revisar; no se fija un horizonte oculto.
- La confirmación vuelve a ejecutar la heurística dentro de una transacción SQLite para rechazar una franja que haya quedado ocupada desde la búsqueda.
- La primera cita confirmada de una fecha crea la jornada y congela un snapshot JSON de parámetros, procedimientos, buffers y cabinas. Las citas siguientes de esa jornada utilizan el mismo snapshot.
- Cancelar una cita conserva el registro histórico y libera su bloque para nuevas recomendaciones. No se permite cancelar desde Agenda una jornada que ya no esté abierta.
- Los registros de citas son datos operativos. La base SQLite local no debe subirse a GitHub.


## Ejecución del día (Fase 4)

La página `03_Ejecucion.py` permite registrar las horas reales en formato `HH:mm`, ya sea con la hora actual de `America/Bogota` o mediante corrección manual. Una cita se considera atendida cuando tiene llegada, inicio y fin coherentes. Si `llegada_real - s_n > τ`, se clasifica como `cancelada_tolerancia` y no se registra servicio; el límite exacto `d_n = τ` todavía está dentro de la tolerancia.

La cabina permanece fija a la asignada en Agenda. Los solapamientos observados en cabina y máquina láser se muestran como advertencias no bloqueantes. Las citas canceladas previamente desde Agenda se materializan como `cancelada_previa` al cerrar. El cierre requiere un estado final para cada cita; una jornada cerrada queda protegida y solo puede reabrirse mediante confirmación explícita.

La Fase 4 registra y congela la ejecución. Al cerrar la jornada, la Fase 5 calcula automáticamente la función objetivo si `w1`, `w2` y `w3` están presentes en el snapshot. Si el snapshot histórico no contiene los pesos, la jornada puede cerrarse y la pantalla Evaluación permite usar la configuración vigente únicamente con autorización explícita; los pesos usados quedan guardados junto al resultado y no se altera el snapshot original.

## Evaluación matemática (Fase 5)

La matemática de la función objetivo está implementada en `engine/objective.py` como código puro. Recibe una duración de jornada `T`, citas ejecutadas y pesos explícitos; no consulta base de datos, interfaz ni reloj del sistema.

- `Z1` es el promedio de `I_n - max(a_n, s_n)` únicamente para citas atendidas. Las inasistencias y cancelaciones no entran en el promedio.
- `Z2` es el promedio de `max(0, F_c - T)` entre las tres cabinas. Una cabina sin servicios tiene `F_c = 0`.
- `Z3` es el promedio de `T - U_c` entre las tres cabinas. No se recorta a cero; si resulta negativo se conserva y se muestra una advertencia.
- `Z = w1·Z1 + w2·Z2 + w3·Z3`. Si no hubo citas atendidas, `Z1` y `Z` se muestran como no calculables; `Z2` y `Z3` siguen disponibles.
- La evaluación guarda los pesos utilizados, la fuente de esos pesos, los insumos relativos a la apertura, resultados por cita y cabina y advertencias.
- Si una jornada evaluada se reabre, se elimina el resultado vigente. Se vuelve a calcular al cerrarla otra vez.

## Simulación y comparación histórica (Fase 6, sustituida en la interfaz)

La descripción siguiente documenta las corridas antiguas conservadas en el historial. La pantalla actual utiliza la comparación de cinco políticas descrita al inicio de este documento.

La página `05_Simulacion.py` permite ejecutar simulaciones sobre jornadas cerradas que ya tengan evaluación guardada. La colaboradora introduce explícitamente el número de réplicas y una seed entera; ambos campos empiezan vacíos y no se asignan valores automáticos.

La comparación muestra tres casos:

- **R — Real:** los resultados calculados con las horas reales registradas.
- **P — Planeado reproducido:** vuelve a ejecutar la agenda original usando los desfases de puntualidad y duraciones observados.
- **H — Heurística con orden aleatorio:** cada réplica mezcla el orden de las solicitudes y vuelve a construir una agenda con Best-Fit y Least-Loaded. Se presenta el promedio de las réplicas completas.

Las mismas citas conservan su desfase `d_n` y su duración real `x_n` en P y en todas las réplicas H. Las inasistencias y cancelaciones por tolerancia siguen canceladas. Las cancelaciones previas no se vuelven a agendar. La cabina se libera al terminar el servicio real y la máquina láser al terminar el servicio más `δ`.

Si una réplica no logra ubicar todas las citas, se marca incompleta y no entra en el promedio H. La pantalla informa cuántas réplicas se completaron y qué citas quedaron sin ubicar. No se calculan percentiles, histogramas, bootstrap, intervalos de confianza ni otros indicadores estadísticos avanzados.

La base SQLite conserva, por cada corrida, la seed, el número solicitado y los conteos de réplicas completas/incompletas, el resumen R/P/H y los insumos necesarios para reproducirla. **No se guardan los resultados individuales de cada réplica ni nombres/teléfonos de clientes en los insumos de simulación.**

El esquema SQLite es ahora la versión 6. La migración `006_simulaciones.sql` crea `corridas_simulacion` para almacenar esos resúmenes.

La simulación utiliza los pesos guardados con la evaluación de la jornada, incluso cuando esos pesos se autorizaron explícitamente desde la configuración vigente para una jornada histórica. No lee pesos actuales para cambiar retrospectivamente el resultado.


## Historial, exportaciones y respaldo (Fase 7)

La página `06_Historial.py` reúne las jornadas registradas, muestra la evolución de `Z1`, `Z2`, `Z3` y `Z`, y permite consultar el detalle de una jornada. Desde esa página se exporta una jornada a Excel (`.xlsx`) o a CSV separado por citas, ejecuciones, evaluación y simulaciones. El libro Excel contiene las hojas `Resumen jornada`, `Citas`, `Ejecuciones`, `Evaluación`, `Detalle evaluación` y `Simulaciones`.

La misma página permite descargar un respaldo consistente de SQLite y restaurar un archivo SteticPro. La restauración comprueba integridad y relaciones foráneas, migra esquemas anteriores compatibles y guarda una copia automática de la base actual en `data/backups/` antes de sustituirla. Los archivos de datos y respaldos locales están excluidos de Git: no los subas al repositorio porque contienen información operativa y datos de clientes.

En Configuración se muestra una estimación de duración por procedimiento basada únicamente en atenciones reales de jornadas cerradas. `μ` es la media observada y `σ` la desviación estándar muestral (`n−1`, requiere al menos dos observaciones). Cada campo se aplica mediante un botón explícito; las sugerencias no se ejecutan automáticamente y no modifican los snapshots históricos.

El modo de generación de jornadas sintéticas sigue diferido. La simulación de esta versión continúa limitada a R/P/H sobre las citas de una jornada existente.

## Recepción y recorrido del centro

Recepción muestra las tres cabinas y la máquina láser. Agenda superpone el horario sugerido y permite elegir otra propuesta. Jornada de hoy y Cierre del día incorporan las horas registradas. En Jornadas anteriores se puede repetir una fecha.

El recorrido usa los horarios del centro y los ajustes guardados en cada jornada. Sin horario, se muestra la distribución de las cabinas. El control **Vista simple** ofrece un plano 2D. La escena incluye Three.js 0.180.0 y las fuentes Jost y Nunito Sans se sirven localmente.
