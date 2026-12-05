-- Esquema inicial de SteticPro (Fase 0).
-- Los parámetros de negocio no se inicializan con valores supuestos.

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS parametros (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    version INTEGER NOT NULL UNIQUE,
    apertura TEXT NULL,
    cierre TEXT NULL,
    k REAL NULL,
    delta REAL NULL,
    tau REAL NULL,
    grilla_g INTEGER NULL,
    w1 REAL NULL,
    w2 REAL NULL,
    w3 REAL NULL,
    creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS procedimientos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL,
    categoria TEXT NOT NULL,
    mu REAL NOT NULL,
    sigma REAL NULL,
    rho REAL NULL,
    requiere_maquina INTEGER NOT NULL CHECK (requiere_maquina IN (0, 1)),
    activo INTEGER NOT NULL DEFAULT 1 CHECK (activo IN (0, 1)),
    UNIQUE (nombre, categoria)
);

CREATE TABLE IF NOT EXISTS cabinas (
    id INTEGER PRIMARY KEY CHECK (id BETWEEN 1 AND 3),
    nombre TEXT NOT NULL UNIQUE,
    colaboradora TEXT NULL
);

CREATE INDEX IF NOT EXISTS idx_procedimientos_activo
    ON procedimientos (activo);
