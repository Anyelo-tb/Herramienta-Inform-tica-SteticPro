-- Fase 6: conservar únicamente el resumen de cada corrida, no resultados por réplica.
CREATE TABLE IF NOT EXISTS corridas_simulacion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jornada_id INTEGER NOT NULL,
    seed TEXT NOT NULL,
    n_replicas INTEGER NOT NULL CHECK (n_replicas > 0),
    replicas_completas INTEGER NOT NULL CHECK (replicas_completas >= 0),
    replicas_incompletas INTEGER NOT NULL CHECK (replicas_incompletas >= 0),
    resumen_json TEXT NOT NULL,
    insumos_json TEXT NOT NULL,
    creada_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (jornada_id) REFERENCES jornadas(id) ON DELETE RESTRICT,
    CHECK (replicas_completas + replicas_incompletas = n_replicas)
);

CREATE INDEX IF NOT EXISTS idx_corridas_simulacion_jornada
    ON corridas_simulacion (jornada_id, creada_en DESC);
