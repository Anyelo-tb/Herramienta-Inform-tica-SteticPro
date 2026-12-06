-- NULL conserva las pausas históricas de todo el centro.
ALTER TABLE bloques_buffer ADD COLUMN cabina_id INTEGER REFERENCES cabinas(id);
