-- Fase 5: resultados reproducibles de la función objetivo por jornada.
CREATE TABLE IF NOT EXISTS evaluaciones_jornada (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    jornada_id INTEGER NOT NULL UNIQUE,
    z1 REAL NULL,
    z2 REAL NOT NULL,
    z3 REAL NOT NULL,
    z_total REAL NULL,
    w1 REAL NOT NULL,
    w2 REAL NOT NULL,
    w3 REAL NOT NULL,
    fuente_pesos TEXT NOT NULL,
    insumos_json TEXT NOT NULL,
    resultado_json TEXT NOT NULL,
    advertencias_json TEXT NOT NULL,
    calculada_en TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (jornada_id) REFERENCES jornadas(id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_evaluaciones_jornada
    ON evaluaciones_jornada (jornada_id);
