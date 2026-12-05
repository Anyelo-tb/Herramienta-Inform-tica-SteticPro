# SteticPro — Especificación para construir la aplicación

> Versión 0.1 (borrador). Las secciones marcadas con **[CONFIRMAR]** son decisiones propuestas por defecto que el autor del proyecto aún debe validar. Cuando una decisión no esté en este documento, **pregunta antes de asumir**.

---

## 0. Instrucciones de trabajo para Claude Code

1. **Lee este documento completo antes de escribir código.** Luego propón un plan por fases (sección 12) y espera confirmación antes de empezar la Fase 1.
2. **Nunca inventes parámetros del modelo.** Los valores de ρ, δ, k, τ, B, pesos w, σ de cada procedimiento, hora de apertura/cierre, etc. **los define el usuario desde la interfaz** (sección 8). No pongas valores por defecto en el código; en la base de datos esos campos nacen vacíos (`NULL`) y la app debe impedir agendar mientras falte alguno (sección 8.5). Los únicos datos precargados son los de la sección 5.2, que provienen del informe.
3. **Separa el motor matemático de la interfaz.** Todo el modelo (heurística, ejecución, función objetivo, simulación) vive en un paquete `engine/` en código puro: sin acceso a base de datos, sin HTTP, sin hora del sistema. Recibe datos y parámetros, devuelve resultados. Debe ser determinista dado un `seed`.
4. **Pruebas obligatorias para el motor** (sección 11). Cada fase termina con pruebas en verde y un resumen de lo construido, y te detienes para revisión.
5. **Todo texto visible al usuario va en español** (Colombia). Zona horaria `America/Bogota`. Fechas `DD/MM/AAAA`, horas en formato 24 h (`HH:mm`).
6. **Explica las decisiones del algoritmo en pantalla** (por qué se recomienda un bloque). Es un proyecto académico que se sustentará; la trazabilidad importa tanto como el resultado.
7. Haz commits pequeños por fase con mensajes descriptivos.

---

## 1. Contexto del proyecto

**Empresa:** Punto Láser Center S.A.S., sede Manizales (servicios estéticos no invasivos: depilación láser, tratamientos faciales, corporales y masajes).

**Problema:** el software actual (EstetiCloud CRM) permite agendar varias citas en el mismo bloque horario sin alertas de capacidad, no valida disponibilidad de cabinas ni de la máquina láser, y no contempla tiempos de alistamiento ni bioseguridad entre servicios. Resultado: solapamiento de citas, retrasos y protocolos ejecutados de forma acelerada.

**Objetivo de la app:** herramienta interna para programar citas respetando capacidad, tiempos de alistamiento y el recurso compartido (máquina láser), y evaluar después, con datos reales de la jornada, qué tan buena fue la agenda frente a alternativas simuladas.

**Usuario único:** la colaboradora/administradora de la sede que agenda las citas. **No hay acceso de clientes**, ni portal de autoagendamiento.

**Fuera de alcance (v1):** pagos y facturación, historias clínicas y consentimientos, recordatorios por WhatsApp, inventarios/logística, integración con EstetiCloud, múltiples sedes, PQRS. **[CONFIRMAR]** si se quiere importar/exportar datos desde EstetiCloud.

---

## 2. Stack técnico propuesto **[CONFIRMAR]**

Aplicación web local (corre en el computador de la sede o en el del estudiante para la sustentación), una sola base de datos de archivo.

| Capa | Propuesta | Motivo |
|---|---|---|
| Motor (`engine/`) | Python 3.12 + NumPy | Simulación Monte Carlo rápida y fácil de probar |
| API | FastAPI + Pydantic | Validación de datos, documentación automática |
| Base de datos | SQLite + SQLAlchemy + Alembic | Sin instalación de servidor, portable |
| Frontend | React + TypeScript + Vite + Tailwind | Vista de agenda tipo línea de tiempo |
| Gráficos | Recharts (o Plotly) | Histogramas y comparaciones |
| Pruebas | pytest (motor y API), Vitest (UI, opcional) | |

Estructura de carpetas sugerida:

```
steticpro/
├─ engine/            # modelo matemático puro (sin I/O)
│  ├─ models.py       # dataclasses: Procedimiento, Cita, Parametros, etc.
│  ├─ blocks.py       # cálculo de Δ
│  ├─ calendars.py    # huecos libres, calendario de cabinas y de máquina
│  ├─ planner.py      # heurística constructiva (planeación)
│  ├─ executor.py     # reproducción de la ejecución (llegadas, inicios, fines, τ)
│  ├─ objective.py    # Z1, Z2, Z3, Z
│  ├─ simulation.py   # comparación por simulación
│  └─ tests/
├─ backend/           # FastAPI, persistencia, endpoints
├─ frontend/          # React
├─ README.md
└─ SPEC.md            # este documento
```

Debe poder arrancarse con un solo comando documentado en el README (por ejemplo `make dev`).

---

## 3. Fundamento del modelo (resumen del informe)

- **Sistema:** una sola fase, multiservidor: **3 cabinas idénticas** `C = {1, 2, 3}`, una colaboradora por cabina, todas capacitadas para todos los procedimientos.
- **Recurso compartido:** **una única máquina depiladora láser** móvil, que no pertenece a ninguna cabina. Los procedimientos con `m_i = 1` necesitan simultáneamente una cabina libre **y** la máquina libre.
- **Agendamiento en línea y miope:** las solicitudes llegan una a una, se confirman al instante, **sin conocer la demanda futura y sin modificar citas ya confirmadas**.
- **Sin overbooking:** cada cabina atiende un cliente a la vez.
- **Sin clientes sin cita.** Si una colaboradora queda libre y nadie espera, permanece inactiva.
- **Sin server pooling** en esta versión (se deja como recomendación futura).
- **Una cita = un procedimiento** (`i(n)`). **[CONFIRMAR]** si una visita puede combinar varios procedimientos (ver sección 13).
- **Tiempo:** `t = 0` es la apertura del centro; `T` es la duración de la jornada (cierre − apertura). Todo el motor trabaja en **minutos desde la apertura**; la conversión a hora de reloj ocurre solo en backend/frontend.

### 3.1 Notación

**Parámetros:** `N` conjunto de citas del día; `n ∈ N`; `i(n)` procedimiento de la cita; `T` duración de la jornada; `m_i ∈ {0,1}` si requiere máquina; `Δ_i` tiempo total reservado; `τ` tolerancia máxima de retraso; `B` bloques buffer fijos de la jornada (no asignables); `μ_i, σ_i` media y desviación estándar de la duración del procedimiento `i`; `k` factor de seguridad; `δ` margen fijo de higienización de la máquina tras cada uso; `ρ` tiempo de alistamiento y bioseguridad por procedimiento; `w1, w2, w3` pesos de la función objetivo.

**Variables de decisión:** `s_n` inicio programado; `[s_n, s_n + Δ_i(n)]` bloque reservado; `c_n` cabina asignada.

**Variables aleatorias de la ejecución:** `d_n` desfase de puntualidad (negativo = llega antes, positivo = tarde); `a_n = s_n + d_n` llegada real; `I_n` inicio real; `F_c` hora en que termina el último servicio de la cabina `c`; `U_c` tiempo efectivo de trabajo de la cabina `c`.

### 3.2 Bloque reservado

```
Δ_i = ρ + μ_i + k·σ_i + m_i·δ
```

`ρ` aplica a todos los procedimientos (alistamiento y bioseguridad). El término `m_i·δ` solo aplica si el procedimiento usa la máquina. **Nota:** en el informe `ρ` es un único valor por procedimiento ("tiempo de alistamiento y bioseguridad para cada procedimiento"), por lo que en la app **`ρ` se define por procedimiento** (campo editable en cada uno), no como un valor global. **[CONFIRMAR]**

### 3.3 Restricciones (se verifican al aceptar cada solicitud)

1. En cualquier instante `t ∈ [0,T]`, a lo sumo 3 citas en paralelo (una por cabina).
2. En cualquier instante, a lo sumo una cita en curso que requiera la máquina (`Σ m_i(n) ≤ 1`).
3. Ninguna cita se solapa con los bloques buffer `B`.
4. `s_n ≥ 0`.
5. `s_n + Δ_i(n) ≤ T`.

Toda agenda producida por la heurística es factible por construcción.

### 3.4 Función objetivo (se evalúa sobre la agenda **ejecutada**, no la planeada)

```
Min Z = w1·Z1 + w2·Z2 + w3·Z3

Z1 = (1/N_a) · Σ_n [ I_n − max(a_n, s_n) ]          espera promedio del cliente
Z2 = (1/3)   · Σ_c max(0, F_c − T)                   tiempo extra promedio de las colaboradoras
Z3 = (1/3)   · Σ_c (T − U_c)                         tiempo inactivo promedio de las colaboradoras
```

Detalles de implementación:
- `Z1` se promedia sobre las citas **efectivamente atendidas** (`N_a`); las canceladas por tolerancia y las inasistencias no tienen `I_n`. **[CONFIRMAR]**
- `max(a_n, s_n)`: un cliente que llega antes de su hora no acumula espera por ese adelanto.
- `U_c` = suma de las duraciones reales de servicio (fin real − inicio real) de las citas atendidas en la cabina `c`.
- Si una cabina no atendió ninguna cita: `F_c = 0` (sin tiempo extra) y `U_c = 0` (inactiva toda la jornada).
- `T − U_c` se calcula tal cual está en el informe (sin recortar a 0). Si diera negativo, registrar una advertencia en el resultado.
- **Las unidades de `Z3` son mucho mayores que las de `Z1`** (minutos de inactividad vs. minutos de espera). La app debe mostrar siempre los tres componentes **crudos** además de `Z` ponderado, y permitir al usuario ver también una versión normalizada (sección 9.5).

### 3.5 Tolerancia τ en la ejecución

Si `d_n ≤ τ`, el cliente conserva su cabina `c_n`. Si `d_n > τ`, la cita se cancela y el tiempo que la colaboradora deja de trabajar queda penalizado por `Z3`.

---

## 4. Heurística constructiva de planeación (módulo principal)

Nombre en el informe: **Heurística Constructiva de Asignación en Línea con Buffer y Recurso Compartido**. Se ejecuta cada vez que la colaboradora registra una solicitud.

### 4.1 Entradas de una solicitud

- Cliente (nombre y teléfono; ver 5.1).
- Procedimiento `i`.
- Fecha deseada.
- **Ventana horaria preferida (opcional):** "desde HH:mm" y "hasta HH:mm" que el cliente acepta. Si se deja vacía, se considera toda la jornada.
- Número de alternativas a mostrar (por defecto 3, configurable).

### 4.2 Algoritmo

Para la fecha elegida, con las citas ya confirmadas de ese día:

1. **Dimensionar el bloque:** `Δ_i = ρ_i + μ_i + k·σ_i + m_i·δ`.
2. **Filtrar franjas factibles (doble calendario).** Para cada cabina `c`:
   - Calcular los **huecos libres** de la cabina: intervalos de `[0,T]` no ocupados por citas confirmadas de esa cabina ni por buffers `B`. Los buffers y los límites de la jornada cuentan como bordes del hueco.
   - Para cada hueco de tamaño `≥ Δ_i`, generar los inicios candidatos `s` alineados a la grilla de tiempo (parámetro `g`, minutos; editable) tales que `[s, s+Δ_i]` quede dentro del hueco y dentro de la ventana horaria preferida.
   - Si `m_i = 1`, descartar los candidatos en los que el calendario global de la máquina no esté **completamente libre** en `[s, s+Δ_i]` (considerando los bloques completos `Δ` de las demás citas con máquina, que ya incluyen `δ`).
3. **Best-Fit:** entre las franjas factibles, escoger la que deje el **menor tiempo sobrante** = `tamaño del hueco − Δ_i`. Se favorecen así las franjas adyacentes a citas, buffers o límites de la jornada.
4. **Least-Loaded:** cuando varias cabinas ofrecen franjas equivalentes bajo Best-Fit (mismo sobrante), asignar la cabina con **menos minutos reservados** en el día hasta ese momento.
5. **Desempates adicionales** (no están en el informe; **[CONFIRMAR]**): primero el `s` más temprano, luego el menor número de cabina. Deben ser deterministas.
6. El resultado `(s_n, c_n)` es el **bloque recomendado**. Las siguientes mejores franjas (mismo orden: sobrante, carga, hora, cabina), con horas de inicio distintas entre sí, se ofrecen como **alternativas**.

> **Interpretación que debe respetar el código [CONFIRMAR]:** el "hueco" de Best-Fit se calcula sobre el calendario de la **cabina**; la disponibilidad de la máquina actúa solo como filtro de factibilidad. Un hueco de cabina donde el sobrante es idéntico para todas las posiciones de inicio se resuelve con el desempate "inicio más temprano".

### 4.3 Confirmación y estados de cita

- La colaboradora **confirma** la recomendación o una alternativa. Se guarda con `origen = recomendada | alternativa | manual`.
- **Cita manual (override):** la colaboradora puede elegir cabina y hora por su cuenta, pero **solo si cumple las restricciones 1–5**; si no, la app lo bloquea y explica cuál restricción se viola. Esto permite medir después cuánto se desvía la práctica de la recomendación. **[CONFIRMAR]**
- Una cita confirmada **nunca se mueve** por nuevas solicitudes. Para cambiarla: cancelar (libera su bloque) y registrar una nueva solicitud.
- Si no hay franja factible en la fecha/ventana pedida: mostrar "sin disponibilidad" y **sugerir los próximos días** con disponibilidad para ese procedimiento (buscar hacia adelante hasta N días, configurable).
- Guardar con cada cita un **registro de decisión**: `Δ` y su desglose, número de franjas factibles evaluadas, sobrante de la elegida, y qué regla desempató (Best-Fit / Least-Loaded / desempate).

### 4.4 Interfaz de este módulo (pantalla "Agenda")

- Selector de fecha.
- **Línea de tiempo con 3 columnas (cabinas)** + una fila/columna adicional para la **máquina láser**; los buffers `B` se dibujan sombreados y no clicables; las citas muestran cliente, procedimiento y bloque reservado completo.
- Panel "Nueva cita": formulario de la 4.1 → tarjeta con la **recomendación** (hora, cabina, `Δ` desglosado en ρ + μ + k·σ + δ, sobrante, regla aplicada) y las alternativas → botón **Confirmar**.
- Vista previa del bloque recomendado resaltado sobre la línea de tiempo antes de confirmar.
- Banner bloqueante si faltan parámetros por definir (8.5).

---

## 5. Datos y modelo de datos

### 5.1 Entidades

| Entidad | Campos principales |
|---|---|
| `Parametros` (versionado) | `apertura` (HH:mm), `cierre` (HH:mm) → `T`; `k`; `delta` (δ); `tau` (τ); `grilla_g`; `w1`, `w2`, `w3`; lista de `BloqueBuffer` (inicio, fin en minutos desde apertura, etiqueta); ajustes de simulación (sección 9) |
| `Procedimiento` | `nombre`, `categoria`, `mu` (μ), `sigma` (σ), `rho` (ρ), `requiere_maquina` (m), `activo` |
| `Cabina` | `id` (1–3), `nombre`, `colaboradora` (nombre) |
| `Cliente` | `nombre`, `telefono` (opcional). Datos mínimos; sin historia clínica |
| `Jornada` | `fecha`, `estado` (`abierta` → `en_ejecucion` → `cerrada`), `parametros_snapshot_id` |
| `Cita` | `jornada`, `cliente`, `procedimiento`, `s_n`, `c_n`, `delta_reservado`, `estado`, `origen`, `registro_decision` (JSON), marcas de creación |
| `Ejecucion` (1:1 con cita) | `llegada_real` (a_n), `inicio_real` (I_n), `fin_real`, `cabina_real`, `estado_final` (`atendida`, `no_asistio`, `cancelada_tolerancia`, `cancelada_previa`), `notas` |
| `EvaluacionJornada` | `jornada`, `Z1`, `Z2`, `Z3`, `Z`, `pesos usados`, `parametros snapshot`, advertencias |
| `CorridaSimulacion` | `jornada`, `seed`, `n_replicas`, `estrategias`, resultados agregados y (opcional) resultados por réplica |

**Regla de integridad:** cada jornada guarda un **snapshot de parámetros y procedimientos** vigentes al crearse la primera cita, para que cambiar la configuración después no altere el análisis de jornadas pasadas. Si la configuración cambia con citas ya agendadas ese día, la app avisa y pide confirmación.

### 5.2 Datos precargados (provienen del informe, Tabla 1)

Solo se precarga `nombre`, `categoria` y `mu` (tiempo de ejecución nominal, minutos). **`sigma`, `rho` y `requiere_maquina` se precargan con `requiere_maquina = 1` únicamente para depilación láser, y `sigma`/`rho` quedan vacíos.**

| Categoría | Procedimiento | μ (min) | Usa máquina |
|---|---|---|---|
| Depilación láser | Zona Mini | 5 | Sí |
| Depilación láser | Zonas pequeñas | 10 | Sí |
| Depilación láser | Zonas medianas | 20 | Sí |
| Depilación láser | Zonas grandes | 60 | Sí |
| Tratamientos faciales | Limpieza facial, Hydrafacial | 45 | No |
| Tratamientos faciales | Plasma, Tensaglow | 60 | No |
| Masajes | Relajante localizado y espalda completa | 40 | No |
| Masajes | Relajante cuerpo entero | 60 | No |
| Tratamientos corporales | Tensalipo, Curvylipo, Celuglow, Tensamax | 60 | No |

> El usuario puede editar, agregar, desactivar o dividir procedimientos (por ejemplo, separar "Limpieza facial" de "Hydrafacial"). Un procedimiento desactivado no se ofrece al agendar pero se conserva en el historial.

---

## 6. Módulo de ejecución real

Pantalla "Ejecución del día" para jornadas `abierta`/`en_ejecucion`. Muestra la agenda del día en la misma línea de tiempo, con el estado de cada cita.

### 6.1 Registros por cita

- **Llegó** → guarda `a_n` (botón con hora actual, editable con selector de hora).
- **Inició servicio** → guarda `I_n` (idem).
- **Terminó servicio** → guarda `fin_real` (idem).
- **No asistió** (inasistencia).
- **Cancelada por tolerancia**: la app **sugiere** esta acción cuando `ahora > s_n + τ` y no hay llegada registrada; la colaboradora confirma.
- **Cabina real** (por defecto `c_n`, modificable si en la práctica se atendió en otra).
- Todos los campos de hora deben poder **registrarse o corregirse manualmente después**, porque la colaboradora puede no tener tiempo de anotar en vivo.

### 6.2 Derivados automáticos

`d_n = a_n − s_n`; espera `I_n − max(a_n, s_n)`; duración real `fin_real − I_n`; indicador de si `d_n > τ`.

### 6.3 Validaciones

- Orden temporal: `a_n ≤ I_n ≤ fin_real` (error bloqueante).
- Dos servicios reales solapados en la misma cabina o dos usos simultáneos de la máquina láser: **advertencia** (no bloqueante, porque describe la realidad), pero queda marcado.
- Cita con `d_n > τ` que igualmente fue atendida: pedir al usuario que elija entre "tratar como atendida" o "tratar como cancelada por tolerancia". **[CONFIRMAR]** (el informe define que se cancela; la realidad puede diferir).

### 6.4 Cierre de jornada

Botón **"Cerrar jornada"**: exige que toda cita tenga un estado final y los tiempos coherentes; congela los datos de ejecución (reabrir permitido con confirmación explícita) y dispara el cálculo de la función objetivo (sección 7).

---

## 7. Evaluación de la función objetivo de la jornada

Pantalla "Evaluación" (jornadas cerradas):

- Tabla con `Z1`, `Z2`, `Z3` (en minutos, crudos), pesos `w1, w2, w3`, contribuciones ponderadas `w·Z` y `Z` total.
- **Detalle por cita:** espera, desfase, estado final.
- **Detalle por cabina:** `F_c`, `U_c`, tiempo extra, tiempo inactivo.
- Línea de tiempo comparativa **planeado vs. real** por cabina.
- Advertencias (datos faltantes, `T − U_c < 0`, solapamientos reales).
- Resultados guardados y reproducibles (se recalcula igual con los mismos datos y snapshot).

---

## 8. Módulo de configuración

Pantalla "Configuración", con secciones:

### 8.1 Parámetros globales
Apertura, cierre (→ `T`), `k`, `δ`, `τ`, grilla `g`, pesos `w1, w2, w3`. Cada campo con unidad, descripción corta del papel en el modelo (tomada de la sección 3) y texto de ayuda sobre su efecto (ej. "k alto → bloques más largos: protege de retrasos pero aumenta inactividad Z3").

### 8.2 Bloques buffer `B`
Lista editable de bloques fijos (inicio, fin, etiqueta, p. ej. "almuerzo"). **[CONFIRMAR]** si los buffers son iguales todos los días o varían por día de la semana.

### 8.3 Procedimientos
CRUD completo: nombre, categoría, `μ`, `σ`, `ρ`, usa máquina, activo. Mostrar `Δ` calculado en vivo con los parámetros actuales como ayuda de verificación.

### 8.4 Cabinas y colaboradoras
Las 3 cabinas, con nombre de la colaboradora asignada (solo informativo en v1).

### 8.5 Estado de completitud
Panel "Parámetros por definir" que lista qué campos están vacíos. **Mientras falte algún parámetro requerido para calcular `Δ` o `Z`, la app bloquea "Nueva cita" y "Evaluación"** y enlaza a donde completarlo. Requeridos para agendar: apertura, cierre, `k`, `δ` (si hay procedimientos con máquina), `g`, y `ρ`, `μ`, `σ` del procedimiento elegido. Requeridos además para evaluar: `τ`, `w1..w3`.

### 8.6 Sugerencia de μ y σ a partir de datos reales
Con las duraciones reales registradas (`fin_real − I_n`) por procedimiento, mostrar media y desviación observadas junto al valor configurado, con un botón para **aplicar** (nunca se aplica solo). Mostrar el tamaño de muestra.

### 8.7 Ajustes de simulación
`n_replicas`, `seed`, distribuciones (sección 9.3), umbrales del veredicto (9.6).

---

## 9. Módulo de simulación y comparación

**Propósito:** un `Z` aislado no dice nada. Para una jornada cerrada, se comparan el `Z` real y el de la agenda planeada contra la **distribución de `Z`** obtenida al reorganizar de muchas maneras **las mismas citas del día**.

### 9.1 Principio metodológico clave: números aleatorios comunes

Para que la comparación sea justa, **todas las agendas comparadas se enfrentan exactamente a la misma realidad**: cada cita conserva su propio desfase de puntualidad `d_n` y su propia duración real de servicio observados en la jornada. Al mover una cita a otra hora `s'_n`, su llegada se recalcula como `a'_n = s'_n + d_n` y su duración se mantiene. Así los resultados no difieren por "suerte", sino por cómo se organizó la agenda. Consecuencias:

- Las citas con `d_n > τ` quedan canceladas en **todas** las agendas; las inasistencias lo son en todas.
- La comparación es **pareada** (misma jornada, mismas citas, mismos desfases y duraciones).

### 9.2 Escenarios que se evalúan

| Id | Escenario | Descripción |
|---|---|---|
| **R** | Real | `Z` calculado con los tiempos realmente registrados (sección 7) |
| **P** | Planeado reproducido | La agenda que produjo la app (`s_n, c_n` confirmados), ejecutada en el simulador con los `d_n` y duraciones observados. Sirve para ver cuánto del `Z` real viene de la agenda y cuánto de cómo se operó |
| **H** | Heurística con orden aleatorio | Por réplica: permutar al azar el orden de llegada de las solicitudes del día y aplicar la **misma heurística** (sección 4) con los mismos parámetros → agenda → simulador. Mide la sensibilidad al orden de llegada |
| **A** | Agenda aleatoria factible | Por réplica: permutar solicitudes y, para cada una, elegir al azar uniformemente entre todas las combinaciones factibles (cabina, inicio en grilla) respetando restricciones 1–5 → simulador. Es la línea base "sin criterio" |
| **S** *(opcional)* | Práctica sin buffers | Misma heurística pero con `Δ = μ` (sin ρ, sin k·σ, sin δ), para aproximar la práctica actual y mostrar el efecto de los buffers. **[CONFIRMAR]** si se incluye |

Con `N ≈ 20` citas es imposible enumerar todas las permutaciones: se usa **muestreo aleatorio** con `n_replicas` configurable y `seed` fijo para reproducibilidad.

### 9.3 Simulador de ejecución (`engine/executor.py`)

Dado una agenda `(s_n, c_n)`, los `d_n` y las duraciones reales `x_n`:

- `a_n = s_n + d_n`. Si `d_n > τ` → cancelada (no se atiende).
- Para cada cabina, atender en orden de `s_n`. Inicio real: **`I_n = max(a_n, s_n, fin real previo en la cabina, liberación de la máquina si m=1)`**. **[CONFIRMAR]** (el informe no especifica explícitamente si el servicio puede empezar antes de `s_n` ni cómo se maneja la máquina en ejecución; esta es la regla propuesta).
- `fin_n = I_n + x_n`. Luego se calculan `F_c`, `U_c` y `Z1, Z2, Z3, Z` con las fórmulas de 3.4.

Para el **modo sintético** (9.7) donde no hay observaciones, `d_n` y `x_n` se muestrean de distribuciones configurables por el usuario: opciones `empírica` (remuestreo de datos reales ya registrados), `normal truncada` con `μ_i, σ_i`, o `lognormal`. **No hay distribución por defecto**: el usuario elige. **[CONFIRMAR]**

### 9.4 Agendas que no caben

En los escenarios **H**, **A** y **S**, un orden de llegada distinto puede dejar sin lugar a alguna cita (la agenda original sí cabía). Tratamiento propuesto **[CONFIRMAR]**: registrar `% de réplicas con citas sin ubicar`, **excluirlas** de las estadísticas de `Z` y mostrar ese porcentaje de forma visible (para que el lector sepa que existe ese sesgo).

### 9.5 Resultados que debe mostrar

Para cada escenario (`P`, `H`, `A`, `S`) y para cada medida (`Z1`, `Z2`, `Z3`, `Z`):

- media, desviación estándar, mínimo, mediana, p5, p25, p75, p95, máximo;
- **posición del `Z` real (R)** en la distribución: percentil y **proporción de agendas simuladas con `Z` menor que el real**;
- histograma de `Z` con líneas verticales marcando R y P;
- diferencia pareada media (`R − escenario`) con intervalo de confianza por bootstrap;
- gráfico de **dispersión Z1 vs. Z3** (o Z2 vs. Z3) de las réplicas con R y P marcados, para ver el trade-off sin depender de los pesos;
- **vista de sensibilidad a pesos:** permitir recalcular `Z` con otros `w` sin volver a simular (se guardan los componentes `Z1, Z2, Z3` de cada réplica, no solo `Z`);
- opción de **normalizar** los componentes (dividir cada uno por la media del escenario aleatorio **A**) para mitigar la diferencia de escala entre `Z1` y `Z3`;
- indicador de **convergencia**: error estándar de la media y curva de la media acumulada vs. número de réplicas.

### 9.6 Veredicto "¿solución favorable?"

Texto automático basado en el percentil del `Z` real frente a **A** (y frente a **H**), con umbrales **configurables** en Configuración (por ejemplo, "muy favorable", "favorable", "similar al azar", "desfavorable"). **[CONFIRMAR]** los umbrales; no hardcodearlos. El veredicto siempre se muestra junto a los números que lo sustentan y a una nota de que depende de los pesos `w` elegidos.

### 9.7 Modo sintético (validación sin datos reales)

El plan de trabajo incluye "simulación de datos". Opción **"Generar jornada sintética"**: el usuario define el número de solicitudes, la mezcla de procedimientos y las distribuciones de `d_n` y de duración (9.3); la app genera solicitudes, las agenda con la heurística, simula la ejecución y permite correr la misma comparación. Todos los parámetros los pone el usuario; nada se inventa por defecto. Las jornadas sintéticas se etiquetan claramente y **nunca se mezclan** con las reales en estadísticas.

### 9.8 Ejecución de corridas largas

Las corridas con muchas réplicas se ejecutan en segundo plano (tarea asíncrona) con **barra de progreso** y posibilidad de cancelar. Los resultados se guardan en la base de datos y se pueden exportar.

---

## 10. Historial y exportación

- Lista de jornadas con fecha, estado, `Z1, Z2, Z3, Z`, percentil frente a A y H.
- Gráfico de evolución de `Z` y sus componentes por jornada.
- **Exportar a Excel/CSV**: citas, ejecución, evaluación y resultados de simulación (para pegar en el informe).
- **Respaldo/restauración** de la base de datos (descargar y cargar el archivo).

---

## 11. Calidad y pruebas

### 11.1 Pruebas unitarias del motor (obligatorias)

Usar fixtures **claramente marcados como solo de prueba** (no son valores de negocio). Casos mínimos:

1. Cálculo de `Δ` con y sin máquina (`m·δ` se anula cuando `m = 0`).
2. Una cita nunca se solapa con otra de la misma cabina ni con un buffer; nunca sale de `[0, T]`.
3. Dos citas con máquina nunca se solapan en tiempo, aunque estén en cabinas distintas (incluyendo el margen `δ`).
4. Una cita con máquina es rechazada en un hueco de cabina libre si la máquina está ocupada, y aceptada cuando se libera.
5. **Best-Fit:** entre dos huecos factibles se elige el de menor sobrante.
6. **Least-Loaded:** con sobrantes iguales se elige la cabina con menos minutos reservados.
7. Desempates deterministas (misma entrada → misma salida).
8. Una cita confirmada no cambia al llegar nuevas solicitudes.
9. Sin disponibilidad: devuelve vacío y sugiere días posteriores.
10. Ejecución: `d_n > τ` cancela; `d_n ≤ τ` conserva cabina; `I_n` respeta cabina y máquina.
11. `Z1, Z2, Z3` coinciden con un cálculo hecho a mano sobre un caso pequeño (documentar el cálculo en el test).
12. Cabina sin citas: `F_c = 0`, `U_c = 0`, `Z3` incluye `T` completo.
13. Simulación: mismo `seed` → mismos resultados; las agendas aleatorias generadas **siempre cumplen** las restricciones 1–5 (prueba de propiedades con muchas réplicas).
14. Números aleatorios comunes: en todos los escenarios, cada cita conserva su `d_n` y duración.

### 11.2 Pruebas de API y de interfaz
Pruebas de endpoints para el flujo completo: configurar → agendar → ejecutar → cerrar → evaluar → simular. Prueba manual guiada documentada para la interfaz.

### 11.3 Criterios de aceptación generales
- Ninguna ruta de la app permite crear una cita que viole las restricciones 1–5.
- La app no ofrece agendar ni evaluar con parámetros requeridos vacíos.
- Todo cálculo mostrado en pantalla se puede rastrear a sus insumos (desglose de `Δ`, componentes de `Z`).
- Una corrida de simulación de 5.000 réplicas para una jornada de ~20 citas termina en un tiempo razonable en un computador de oficina **[CONFIRMAR objetivo, p. ej. < 60 s]**.

---

## 12. Plan por fases (cada fase termina con pruebas y alto para revisión)

| Fase | Contenido | Resultado verificable |
|---|---|---|
| **0** | Estructura del repo, README, arranque con un comando, esquema de BD, `Parametros` y `Procedimiento` con datos de 5.2 | App vacía corre; BD creada con los procedimientos precargados |
| **1** | Pantalla de **Configuración** completa (8.1–8.5) | Se pueden editar todos los parámetros; el panel de completitud bloquea correctamente |
| **2** | **Motor de planeación** (`blocks`, `calendars`, `planner`) con pruebas 1–9 | Pruebas verdes; sin UI aún |
| **3** | Pantalla **Agenda** + API de solicitudes (recomendación, alternativas, confirmación, cancelación, registro de decisión) | Flujo de agendar completo en la interfaz |
| **4** | Módulo de **Ejecución** (registro de llegadas, inicios, fines; validaciones; cierre de jornada) | Una jornada puede ejecutarse y cerrarse |
| **5** | **Función objetivo** y pantalla de Evaluación (pruebas 10–12) | `Z1, Z2, Z3, Z` correctos y trazables |
| **6** | **Simulación simplificada** (R, P y H; órdenes aleatorios con seed; mismas observaciones; resumen sin estadísticas avanzadas) | Comparación de Z1, Z2, Z3 y Z entre la jornada real, la agenda original reproducida y el promedio de agendas reconstruidas |
| **7** | Historial, exportaciones, respaldo/restauración y sugerencia de μ y σ | Historial y administración de datos disponibles; el modo sintético queda diferido |
| **8** | Pulido, documentación de usuario y guion de demostración para la sustentación | README final y datos demo marcados como sintéticos |

---

## 13. Decisiones pendientes **[CONFIRMAR]**

Resumen de lo que aún debe definir el autor (cada una tiene una propuesta por defecto arriba):

1. Stack técnico (sección 2) y dónde se ejecutará la app (¿PC de la sede, portátil del estudiante, servidor?).
2. ¿`ρ` es por procedimiento (propuesto) o un valor global?
3. ¿Una cita puede incluir varios procedimientos o zonas en la misma visita?
4. ¿Se permite el agendamiento **manual** (override) respetando las restricciones?
5. Desempates de la heurística (inicio más temprano, luego cabina menor) y cálculo del hueco solo sobre la cabina.
6. Regla de inicio real en el simulador (`I_n = max(a_n, s_n, cabina libre, máquina libre)`).
7. Tratamiento de citas con `d_n > τ` que sí se atendieron.
8. Qué hacer con réplicas donde no caben todas las citas (propuesto: excluir y reportar el porcentaje).
9. Escenario **S** (práctica sin buffers): ¿incluirlo?
10. Distribuciones para el modo sintético y para el remuestreo.
11. Umbrales del veredicto y número de réplicas por defecto.
12. Buffers: ¿iguales todos los días o por día de la semana? ¿Horarios distintos por día (sábados, festivos)?
13. ¿Se necesita algún tipo de acceso con clave (PIN) para la colaboradora?
14. ¿Importar/exportar datos desde EstetiCloud o solo CSV propio?
15. ¿Se debe sugerir automáticamente la **siguiente sesión** (20–30 días después, según el proceso del informe)? Por ahora fuera de alcance.


## 14. Decisiones confirmadas durante el desarrollo (actualización del usuario)

Esta sección registra decisiones confirmadas durante la implementación de las fases 0–7. En caso de diferencia, estas decisiones complementan o sustituyen los puntos `[CONFIRMAR]` correspondientes.

- **Tecnología:** Python + Streamlit + SQLite local. GitHub es el repositorio de código; la aplicación se ejecuta inicialmente en el computador de la sede. Sin login, sin integración con EstetiCloud y sin importación CSV en esta etapa.
- **Procedimientos y citas:** `ρ` se configura por procedimiento y se mantiene la regla de una cita por procedimiento.
- **Agenda:** la heurística presenta una recomendación y otras franjas factibles no recomendadas. Best-Fit se calcula sobre el hueco de cabina; el inicio más temprano se utiliza como desempate antes del menor número de cabina. Los bloques se redondean hacia arriba al siguiente múltiplo de `g`.
- **Calendario:** se mantiene un horario general y los buffers son editables por el usuario.
- **Tolerancia:** si `d_n > τ`, la cita se cancela y no se atiende; `d_n = τ` permanece dentro de la tolerancia. La `τ` vigente debe estar definida antes de agendar para quedar incluida en el snapshot de la jornada y hacer reproducible la clasificación.
- **Cabina:** la cabina asignada en Agenda no cambia durante la ejecución; no se permite editarla en la pantalla de ejecución.
- **Recursos reales:** la cabina se considera ocupada durante el servicio real. La máquina láser se considera ocupada desde el inicio hasta el fin real más `δ`. Los solapamientos reales se reportan como advertencias no bloqueantes.
- **Ejecución:** se registran o corrigen horas en formato `HH:mm`. Una jornada requiere estado final para todas sus citas antes de cerrar; una jornada cerrada solo se edita después de una reapertura confirmada.
- **Simulación:** se prioriza replicar órdenes alternativas de las mismas citas y comparar agendas factibles. No se requieren, en la primera implementación de simulación, los indicadores estadísticos avanzados enumerados originalmente en 9.5.


## 15. Implementación de la Fase 5 — Evaluación matemática

- `engine/objective.py` implementa `Z1`, `Z2`, `Z3` y `Z` en código puro, determinista y sin acceso a persistencia, Streamlit ni reloj del sistema.
- Todos los tiempos que recibe el motor están expresados en minutos relativos a la apertura. La conversión desde `HH:mm` se realiza en `services/evaluacion_service.py`.
- `Z1` se calcula únicamente sobre citas atendidas. Las inasistencias y cancelaciones se conservan en el detalle, pero no tienen espera de servicio.
- Si no hubo citas atendidas, `Z1` y `Z` son `NULL`/no calculables; no se sustituye el promedio indefinido por cero. `Z2` y `Z3` sí se calculan.
- `Z2` y `Z3` se promedian entre las tres cabinas. Si una cabina no tuvo citas, `F_c = 0` y `U_c = 0`.
- `Z3` se calcula como `T - U_c` sin truncamiento. Un resultado negativo se conserva y genera advertencia.
- El cierre calcula automáticamente la evaluación con `w1`, `w2` y `w3` del snapshot, si están disponibles. Si faltan en jornadas históricas, la pantalla Evaluación requiere autorización expresa para usar los pesos vigentes; la fuente y valores quedan persistidos sin modificar el snapshot original.
- `evaluaciones_jornada` conserva pesos, fuente, insumos, resultados detallados y advertencias. Al reabrir una jornada se elimina la evaluación vigente para recalcularla después del siguiente cierre.
- La pantalla `04_Evaluacion.py` muestra componentes crudos, contribuciones ponderadas, resumen por cabina, detalle por cita, comparación de horas programadas y reales y advertencias.
- La migración `005_evaluacion.sql` eleva el esquema SQLite a versión 5.
- Las cifras numéricas de las pruebas de esta fase son fixtures exclusivamente sintéticos, no parámetros recomendados ni valores de operación.


## 16. Implementación de la Fase 6 — Simulación simplificada

La decisión del usuario de simplificar la simulación prevalece sobre los análisis estadísticos avanzados de las secciones 9.5–9.8. La versión implementada compara R, P y H:

- **R — Real:** función objetivo de la ejecución observada en la jornada.
- **P — Planeado reproducido:** simula la agenda confirmada originalmente (`s_n`, `c_n`) con los mismos desfases de puntualidad y duraciones reales observadas.
- **H — Heurística con orden aleatorio:** en cada réplica se permuta el orden de las solicitudes vigentes de la jornada y se vuelve a aplicar la heurística de planeación Best-Fit/Least-Loaded.

Reglas de implementación:

- El motor de ejecución está en `engine/executor.py` y la simulación en `engine/simulation.py`; ambos son código puro.
- El usuario introduce el número de réplicas y una seed entera en la pantalla Simulación. No se asignan valores automáticos.
- La misma cita conserva su desfase `d_n` y duración real `x_n` al reproducirse en P y en todas las réplicas H (números aleatorios comunes).
- Los no-show y las cancelaciones por tolerancia continúan cancelados en todas las agendas. Las cancelaciones previas se excluyen de la reconstrucción y se mantienen como tales al calcular el resultado.
- En la ejecución simulada, la cabina se libera al fin real del servicio y la máquina se libera al fin real más `δ`, de acuerdo con la decisión confirmada por el usuario.
- Las réplicas donde no se puedan ubicar todas las solicitudes se contabilizan como incompletas y no participan en el promedio H. La interfaz informa cuántas hubo y qué citas quedaron sin ubicar.
- La interfaz muestra Z1, Z2, Z3 y Z para R, P y el promedio H. No se implementan histogramas, percentiles, bootstrap, intervalos de confianza, sensibilidad estadística, escenarios A/S, distribuciones sintéticas ni veredictos automáticos.
- No se guardan resultados individuales por réplica. `corridas_simulacion` almacena la seed, número solicitado y conteos de réplicas completas/incompletas, resumen agregado y los insumos suficientes para reproducir la corrida.
- La simulación requiere una jornada cerrada y una evaluación guardada; usa exactamente los pesos registrados en esa evaluación, no los valores actuales de Configuración.
- La migración `006_simulaciones.sql` eleva el esquema SQLite a versión 6.
- Los valores numéricos usados en pruebas son exclusivamente fixtures sintéticos, no parámetros ni recomendaciones de negocio.

La Fase 6 incorpora los siguientes archivos principales: `engine/executor.py`, `engine/simulation.py`, `repositories/simulacion_repository.py`, `services/simulacion_service.py`, `pages/05_Simulacion.py`, `database/migrations/006_simulaciones.sql` y `engine/tests/test_simulation.py` / `tests/test_simulacion_service.py`.


## 17. Implementación de la Fase 7 — Historial, exportación y respaldo

La Fase 7 incorpora historial de jornadas, exportación CSV/Excel, respaldo/restauración de SQLite y sugerencias de duración por procedimiento. No se agrega un esquema de tablas: la implementación utiliza las tablas existentes hasta la versión 6.

### Historial

- `pages/06_Historial.py` presenta las jornadas ordenadas por fecha, su estado, cantidad de citas, atenciones, inasistencias, cancelaciones, `Z1`, `Z2`, `Z3`, `Z` y cantidad de corridas de simulación.
- La vista de evolución grafica los componentes de la función objetivo y `Z` para jornadas con evaluación calculable.
- El detalle de una jornada incluye las citas y sus tiempos, la evaluación guardada y el resumen de la última corrida R/P/H, cuando existe.
- Los nombres históricos de procedimientos y cabinas se recuperan del snapshot de la jornada, no de la configuración actual.

### Exportaciones

- Se permite exportar una jornada seleccionada como un libro `.xlsx` con hojas `Resumen jornada`, `Citas`, `Ejecuciones`, `Evaluación`, `Detalle evaluación` y `Simulaciones`.
- También se ofrecen archivos CSV separados para citas, ejecuciones, evaluación y simulaciones. Los CSV utilizan UTF-8 con BOM para facilitar su apertura en hojas de cálculo.
- Los archivos incluyen los campos operativos necesarios para revisar el trabajo y preparar el informe. Los insumos de simulación no agregan nombres ni teléfonos de clientes.
- Se neutralizan cadenas de texto que puedan interpretarse como fórmulas al abrir archivos exportados.
- La generación de `.xlsx` utiliza la dependencia `XlsxWriter`.

### Respaldo y restauración

- La página de Historial permite descargar un respaldo consistente mediante la API de copia de SQLite.
- La restauración exige confirmación explícita, valida la cabecera SQLite, `integrity_check`, las tablas requeridas y las relaciones foráneas.
- Los respaldos con esquema anterior compatible se migran en un archivo temporal antes del reemplazo. Se rechazan archivos inválidos o respaldos creados por una versión más reciente de SteticPro.
- Antes de reemplazar la base actual, se conserva automáticamente una copia local en `data/backups/`. El reemplazo del archivo se realiza de forma atómica.
- Los datos SQLite y los respaldos locales están excluidos de Git.

### Sugerencias de μ y σ

- La sección de Configuración agrupa duraciones reales de servicios atendidos en jornadas cerradas por procedimiento. No utiliza inasistencias, cancelaciones ni registros de jornadas abiertas.
- `μ` sugerida es la media aritmética de las duraciones observadas. `σ` sugerida es la desviación estándar muestral (`n−1`); se requiere un mínimo de dos observaciones válidas para calcularla.
- La interfaz muestra el tamaño de muestra y los valores configurados frente a los observados. Hay acciones separadas para aplicar `μ` y `σ`; ninguna sugerencia se aplica automáticamente.
- Aplicar una sugerencia actualiza únicamente el campo seleccionado del procedimiento vigente. No altera `ρ`, los demás parámetros ni snapshots de jornadas previas.

### Alcance diferido

El modo de generación de jornadas sintéticas se mantiene fuera de esta entrega. La simulación implementada sigue limitada a comparar las combinaciones de las citas de una jornada existente mediante los escenarios R/P/H, de acuerdo con la simplificación confirmada para la Fase 6.

### Archivos principales

`repositories/historial_repository.py`, `services/historial_service.py`, `services/export_service.py`, `services/backup_service.py`, `services/duracion_service.py`, `components/configuracion/sugerencias_duracion.py`, `pages/06_Historial.py` y `tests/test_phase7.py`.
