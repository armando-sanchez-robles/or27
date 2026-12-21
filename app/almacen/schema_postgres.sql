-- Esquema PostgreSQL + pgvector para OR27 (rg-or27-lab-centralus)
-- Reemplaza datos/orquestador.sqlite y datos/memoria.sqlite

CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS orquestador;
CREATE SCHEMA IF NOT EXISTS memoria;

-- =========================================================================
-- Esquema transaccional: orquestador
-- =========================================================================

CREATE TABLE IF NOT EXISTS orquestador.tasks (
    id TEXT PRIMARY KEY,
    request TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    plan TEXT NOT NULL DEFAULT '[]',
    review TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL,
    veredicto TEXT NOT NULL DEFAULT '',
    flujo TEXT NOT NULL DEFAULT '{}',
    generation INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS orquestador.events (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    model TEXT NOT NULL,
    duration DOUBLE PRECISION NOT NULL,
    cost DOUBLE PRECISION,
    status TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT '',
    created DOUBLE PRECISION NOT NULL,
    categoria TEXT NOT NULL DEFAULT '',
    motivo TEXT NOT NULL DEFAULT '',
    modelo_real TEXT NOT NULL DEFAULT '',
    version TEXT NOT NULL DEFAULT '',
    calidad TEXT NOT NULL DEFAULT '',
    codigo TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS orquestador.messages (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    turno INTEGER NOT NULL,
    rol TEXT NOT NULL,
    contenido TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    sha256 TEXT NOT NULL,
    UNIQUE (task_id, turno, rol)
);

CREATE TABLE IF NOT EXISTS orquestador.turns (
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    turno INTEGER NOT NULL,
    request TEXT NOT NULL,
    status TEXT NOT NULL,
    stage TEXT NOT NULL,
    plan TEXT NOT NULL,
    review TEXT NOT NULL,
    error TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL,
    veredicto TEXT NOT NULL,
    PRIMARY KEY (task_id, turno)
);

CREATE TABLE IF NOT EXISTS orquestador.snapshots (
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    turno INTEGER NOT NULL,
    manifest TEXT NOT NULL,
    review TEXT NOT NULL,
    status TEXT NOT NULL,
    veredicto TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (task_id, turno)
);

CREATE TABLE IF NOT EXISTS orquestador.snapshot_revisions (
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    turno INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    manifest TEXT NOT NULL,
    review TEXT NOT NULL,
    status TEXT NOT NULL,
    veredicto TEXT NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (task_id, turno, revision)
);

CREATE TABLE IF NOT EXISTS orquestador.decisions (
    proyecto TEXT NOT NULL,
    clave TEXT NOT NULL,
    turno INTEGER NOT NULL,
    valor TEXT NOT NULL,
    origen TEXT NOT NULL,
    sustituida_en INTEGER,
    PRIMARY KEY (proyecto, clave, turno)
);

CREATE TABLE IF NOT EXISTS orquestador.captures (
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    profile TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    payload TEXT NOT NULL,
    real TEXT NOT NULL,
    cost DOUBLE PRECISION,
    event_id BIGINT,
    created DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (task_id, stage, profile, input_sha256)
);

CREATE INDEX IF NOT EXISTS events_por_tarea ON orquestador.events (task_id, id);
CREATE INDEX IF NOT EXISTS messages_por_tarea ON orquestador.messages (task_id, turno, id);
CREATE INDEX IF NOT EXISTS decisions_vigentes ON orquestador.decisions (proyecto, clave, sustituida_en);
CREATE INDEX IF NOT EXISTS tasks_status_created ON orquestador.tasks (status, created DESC);

-- =========================================================================
-- Esquema derivado (búsqueda híbrida RRF): memoria
-- =========================================================================

CREATE TABLE IF NOT EXISTS memoria.chunks (
    id BIGSERIAL PRIMARY KEY,
    proyecto TEXT NOT NULL,
    tarea TEXT NOT NULL,
    turno INTEGER NOT NULL,
    ambito TEXT NOT NULL,
    ruta TEXT NOT NULL,
    simbolo TEXT NOT NULL,
    tipo TEXT NOT NULL,
    linea_inicio INTEGER NOT NULL,
    linea_fin INTEGER NOT NULL,
    sha256 TEXT NOT NULL,
    snapshot TEXT NOT NULL,
    vigente BOOLEAN NOT NULL DEFAULT TRUE,
    modelo TEXT NOT NULL DEFAULT '',
    texto TEXT NOT NULL,
    embedding vector(384),
    tsv tsvector GENERATED ALWAYS AS (
        to_tsvector('spanish', coalesce(ruta, '') || ' ' || coalesce(simbolo, '') || ' ' || coalesce(texto, ''))
    ) STORED,
    UNIQUE (proyecto, ambito, ruta, linea_inicio, sha256)
);

CREATE TABLE IF NOT EXISTS memoria.consultas (
    sha256 TEXT PRIMARY KEY,
    modelo TEXT NOT NULL,
    vector BYTEA NOT NULL
);

CREATE TABLE IF NOT EXISTS memoria.meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS memoria_chunks_vigentes ON memoria.chunks (proyecto, ambito, vigente);
CREATE INDEX IF NOT EXISTS memoria_chunks_tsv ON memoria.chunks USING GIN (tsv);
CREATE INDEX IF NOT EXISTS memoria_chunks_embedding_hnsw
    ON memoria.chunks USING hnsw (embedding vector_cosine_ops)
    WHERE embedding IS NOT NULL;
