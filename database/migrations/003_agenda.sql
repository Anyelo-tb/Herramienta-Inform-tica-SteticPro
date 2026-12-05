-- Fase 3: persistencia de clientes, jornadas y citas confirmadas/canceladas.
-- El snapshot JSON conserva los parámetros, procedimientos, buffers y cabinas
-- vigentes cuando se confirma la primera cita de cada jornada.

CREATE TABLE IF NOT EXISTS clientes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL CHECK (length(trim(nombre)) > 0),
    telefono TEXT NULL,
    creado_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS jornadas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha TEXT NOT NULL UNIQUE,
    estado TEXT NOT NULL DEFAULT 'abierta'
        CHECK (estado IN ('abierta', 'en_ejecucion', 'cerrada')),
    snapshot_json TEXT NULL,
    creada_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS citas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jornada_id INTEGER NOT NULL,
    cliente_id INTEGER NOT NULL,
    procedimiento_id INTEGER NOT NULL,
    s_n INTEGER NOT NULL CHECK (s_n >= 0),
    c_n INTEGER NOT NULL CHECK (c_n BETWEEN 1 AND 3),
    delta_reservado INTEGER NOT NULL CHECK (delta_reservado > 0),
    estado TEXT NOT NULL DEFAULT 'confirmada'
        CHECK (estado IN ('confirmada', 'cancelada')),
    origen TEXT NOT NULL CHECK (origen IN ('recomendada', 'alternativa', 'manual')),
    registro_decision TEXT NOT NULL,
    creada_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    cancelada_en TEXT NULL,
    FOREIGN KEY (jornada_id) REFERENCES jornadas(id) ON DELETE RESTRICT,
    FOREIGN KEY (cliente_id) REFERENCES clientes(id) ON DELETE RESTRICT,
    FOREIGN KEY (procedimiento_id) REFERENCES procedimientos(id) ON DELETE RESTRICT,
    FOREIGN KEY (c_n) REFERENCES cabinas(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_jornadas_fecha ON jornadas (fecha);
CREATE INDEX IF NOT EXISTS idx_citas_jornada_estado ON citas (jornada_id, estado);
CREATE INDEX IF NOT EXISTS idx_citas_cabina_inicio ON citas (jornada_id, c_n, s_n);
