# SteticPro

Aplicación interna para programar citas y evaluar agendas de Punto Láser Center S.A.S.

## Estado actual

**Fase 0 — Estructura y base de datos.** Esta versión crea la aplicación Streamlit, inicializa SQLite y carga los procedimientos expresamente incluidos en la sección 5.2 de `SPEC.md`.

La interfaz todavía no permite configurar parámetros ni agendar citas. Esas funciones se desarrollarán en las siguientes fases y no deben considerarse implementadas.

## Requisitos

- Python 3.12 recomendado (el proyecto admite Python 3.11 a 3.15).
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

Streamlit mostrará la dirección local en la terminal y abrirá la aplicación en el navegador.

## Ejecutar pruebas

```bash
python -m pytest
```

Las pruebas usan una base de datos temporal; no modifican la base de datos local de la aplicación.

## Base de datos

La primera ejecución crea `data/steticpro.sqlite3`. La carpeta `data/` está excluida de Git para evitar publicar bases de datos o información operativa.

Para utilizar otra ruta local, define `STETICPRO_DB_PATH` antes de iniciar la aplicación.

En Fase 0 se crean estas tablas:

- `parametros`: se crea la versión inicial, pero apertura, cierre, `k`, `δ`, `τ`, grilla y pesos permanecen en `NULL`.
- `procedimientos`: catálogo inicial de la sección 5.2. Se precargan únicamente nombre, categoría, `μ` y el indicador de uso de máquina; `σ` y `ρ` permanecen en `NULL`.
- `cabinas`: cabinas 1, 2 y 3; el nombre de la colaboradora queda vacío.

Los nombres agrupados de la tabla 5.2 se conservan como aparecen en la especificación. La especificación contempla que puedan editarse o dividirse posteriormente.

## Decisiones de arquitectura

- Streamlit constituye la interfaz; no se incorpora una API separada en esta versión.
- SQLite se utiliza mediante la biblioteca estándar `sqlite3`, evitando dependencias innecesarias para una aplicación local de una sola base de datos.
- `engine/` queda separado de la interfaz y la persistencia. En Fase 0 solo se crea el paquete; no contiene todavía cálculos matemáticos.
- Los archivos de base de datos quedan fuera del repositorio Git.
- La referencia horaria de la aplicación es `America/Bogota`.

## Alcance y seguridad de datos

Esta versión está pensada para ejecución local. No subas a GitHub la base de datos real ni información identificable de clientes. El repositorio debería mantenerse privado si contiene documentación interna del negocio.

El despliegue en Streamlit Community Cloud no se configura en esta fase: su almacenamiento local no garantiza persistencia de los archivos. Antes de usar una base de datos con información operativa en un servicio alojado habrá que definir una estrategia de persistencia y acceso.
