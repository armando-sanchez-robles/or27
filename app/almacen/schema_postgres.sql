-- Esquema Cloud SQL for PostgreSQL 16 + pgvector para OR27 (or27-lab-2026)
-- Incluye estado transaccional, event_log append-only, cola durable jobs y memoria híbrida ('simple' + 'spanish' + vector 768)

CREATE EXTENSION IF NOT EXISTS vector;

CREATE SCHEMA IF NOT EXISTS orquestador;
CREATE SCHEMA IF NOT EXISTS memoria;

-- =========================================================================
-- Esquema transaccional y ejecución durable: orquestador
-- =========================================================================

CREATE TABLE IF NOT EXISTS orquestador.schema_migrations (
    version TEXT PRIMARY KEY,
    descripcion TEXT NOT NULL,
    applied_at DOUBLE PRECISION NOT NULL
);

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
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE RESTRICT,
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
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE RESTRICT,
    stage TEXT NOT NULL,
    profile TEXT NOT NULL,
    input_sha256 TEXT NOT NULL,
    payload TEXT NOT NULL,
    real TEXT NOT NULL,
    cost DOUBLE PRECISION,
    event_id BIGINT,
    manifest JSONB NOT NULL DEFAULT '{}'::jsonb,
    created DOUBLE PRECISION NOT NULL,
    PRIMARY KEY (task_id, stage, profile, input_sha256)
);

-- Registro append-only de eventos OR27Event (compatible AG-UI / SSE Last-Event-ID; admite task_id sintéticos de conectores/sistema sin romper FK)
CREATE TABLE IF NOT EXISTS orquestador.event_log (
    seq BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL,
    turno INTEGER NOT NULL DEFAULT 1,
    event_type TEXT NOT NULL,
    trace_id TEXT NOT NULL DEFAULT '',
    parent_event_id BIGINT,
    actor TEXT NOT NULL DEFAULT '',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    prev_hash TEXT NOT NULL DEFAULT '',
    entry_hash TEXT NOT NULL DEFAULT '',
    orden_tarea INTEGER NOT NULL DEFAULT 0,
    created DOUBLE PRECISION NOT NULL
);

ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS prev_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS entry_hash TEXT NOT NULL DEFAULT '';
ALTER TABLE orquestador.event_log ADD COLUMN IF NOT EXISTS orden_tarea INTEGER NOT NULL DEFAULT 0;

CREATE OR REPLACE FUNCTION orquestador.impedir_mutacion_event_log()
RETURNS TRIGGER AS $$
BEGIN
    RAISE EXCEPTION 'orquestador.event_log es append-only inmutable (UPDATE/DELETE prohibidos)';
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS event_log_inmutable_trg ON orquestador.event_log;
CREATE TRIGGER event_log_inmutable_trg
BEFORE DELETE OR UPDATE ON orquestador.event_log
FOR EACH ROW EXECUTE FUNCTION orquestador.impedir_mutacion_event_log();

-- Libro mayor financiero append-only (FinOps for AI / FOCUS)
CREATE TABLE IF NOT EXISTS orquestador.cost_ledger (
    id BIGSERIAL PRIMARY KEY,
    task_id TEXT NOT NULL,
    turno INTEGER NOT NULL DEFAULT 1,
    event_id BIGINT,
    tenant_id TEXT NOT NULL DEFAULT 'personal',
    agent_role TEXT NOT NULL,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    familia TEXT NOT NULL DEFAULT '',
    region TEXT NOT NULL DEFAULT 'global',
    pricing_version TEXT NOT NULL,
    token_source TEXT NOT NULL DEFAULT 'estimated',
    input_tokens INTEGER NOT NULL DEFAULT 0,
    output_tokens INTEGER NOT NULL DEFAULT 0,
    cache_read_tokens INTEGER NOT NULL DEFAULT 0,
    cache_write_tokens INTEGER NOT NULL DEFAULT 0,
    reasoning_tokens INTEGER NOT NULL DEFAULT 0,
    imagenes INTEGER NOT NULL DEFAULT 0,
    vcpu_segundos DOUBLE PRECISION NOT NULL DEFAULT 0,
    gib_segundos DOUBLE PRECISION NOT NULL DEFAULT 0,
    api_equivalente_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    gcp_bruto_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    desembolso_neto_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    ahorro_ultra_usd DOUBLE PRECISION NOT NULL DEFAULT 0,
    modalidad_cobertura TEXT NOT NULL DEFAULT '',
    created DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS cost_ledger_task_idx ON orquestador.cost_ledger (task_id, id);
CREATE INDEX IF NOT EXISTS cost_ledger_created_idx ON orquestador.cost_ledger (created DESC, tenant_id);

-- Registro de Virtual API Keys multi-tenant (solo prefijo + HMAC-SHA256 con pepper de Secret Manager)
CREATE TABLE IF NOT EXISTS orquestador.virtual_api_keys (
    id TEXT PRIMARY KEY,
    key_prefix TEXT NOT NULL,
    key_hmac_sha256 TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    tenant_id TEXT NOT NULL,
    allowed_models JSONB NOT NULL DEFAULT '[]'::jsonb,
    rpm_limit INTEGER NOT NULL DEFAULT 60,
    tpm_limit INTEGER NOT NULL DEFAULT 250000,
    max_daily_usd DOUBLE PRECISION NOT NULL DEFAULT 15.0,
    modo_finops TEXT NOT NULL DEFAULT 'simulacion_paralela',
    status TEXT NOT NULL DEFAULT 'active',
    replaced_by TEXT NOT NULL DEFAULT '',
    grace_until DOUBLE PRECISION,
    expires_at DOUBLE PRECISION,
    last_used_at DOUBLE PRECISION,
    created DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS virtual_api_keys_tenant_idx ON orquestador.virtual_api_keys (tenant_id, status);

-- Bitácora forense append-only de uso, rotación y denegación de credenciales (cero secretos)
CREATE TABLE IF NOT EXISTS orquestador.credential_audit_log (
    id BIGSERIAL PRIMARY KEY,
    action TEXT NOT NULL,
    outcome TEXT NOT NULL,
    actor TEXT NOT NULL DEFAULT '',
    tenant_id TEXT NOT NULL DEFAULT '',
    key_id TEXT NOT NULL DEFAULT '',
    key_prefix TEXT NOT NULL DEFAULT '',
    resource TEXT NOT NULL DEFAULT '',
    detail JSONB NOT NULL DEFAULT '{}'::jsonb,
    created DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS credential_audit_created_idx ON orquestador.credential_audit_log (created DESC, outcome);

-- Cola durable de trabajos con leases, heartbeats, reintentos y cancelación real
CREATE TABLE IF NOT EXISTS orquestador.jobs (
    id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL REFERENCES orquestador.tasks(id) ON DELETE CASCADE,
    turno INTEGER NOT NULL DEFAULT 1,
    kind TEXT NOT NULL DEFAULT 'ejecutar_tarea',
    status TEXT NOT NULL,
    worker_id TEXT NOT NULL DEFAULT '',
    attempt INTEGER NOT NULL DEFAULT 0,
    max_attempts INTEGER NOT NULL DEFAULT 3,
    available_at DOUBLE PRECISION NOT NULL,
    lease_until DOUBLE PRECISION,
    heartbeat_at DOUBLE PRECISION,
    cancel_requested BOOLEAN NOT NULL DEFAULT FALSE,
    idempotency_key TEXT UNIQUE,
    last_error TEXT NOT NULL DEFAULT '',
    payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS events_por_tarea ON orquestador.events (task_id, id);
CREATE INDEX IF NOT EXISTS messages_por_tarea ON orquestador.messages (task_id, turno, id);
CREATE INDEX IF NOT EXISTS decisions_vigentes ON orquestador.decisions (proyecto, clave, sustituida_en);
CREATE INDEX IF NOT EXISTS tasks_status_created ON orquestador.tasks (status, created DESC);
CREATE INDEX IF NOT EXISTS event_log_task_seq ON orquestador.event_log (task_id, seq);
CREATE INDEX IF NOT EXISTS jobs_claim_idx ON orquestador.jobs (status, available_at, lease_until);
CREATE INDEX IF NOT EXISTS jobs_task_idx ON orquestador.jobs (task_id, created DESC);

-- Gemelos Organizacionales, Estudios Digitales Vivos y Academia Departamental (ADR-034)
CREATE TABLE IF NOT EXISTS orquestador.biblioteca_departamental (
    id TEXT PRIMARY KEY,
    empresa_id TEXT NOT NULL,
    departamento_id TEXT NOT NULL,
    tipo_obra TEXT NOT NULL,
    titulo TEXT NOT NULL,
    autores TEXT NOT NULL DEFAULT '',
    anio INTEGER NOT NULL DEFAULT 0,
    identificador_externo TEXT NOT NULL DEFAULT '',
    fuente TEXT NOT NULL DEFAULT '',
    url_origen TEXT NOT NULL DEFAULT '',
    sha256 TEXT NOT NULL,
    resumen TEXT NOT NULL DEFAULT '',
    fragmentos_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created DOUBLE PRECISION NOT NULL,
    UNIQUE (empresa_id, departamento_id, sha256)
);

CREATE INDEX IF NOT EXISTS bib_depto_emp_idx ON orquestador.biblioteca_departamental (empresa_id, departamento_id);

CREATE TABLE IF NOT EXISTS orquestador.empresas_gemelas (
    id TEXT PRIMARY KEY,
    nombre TEXT NOT NULL,
    arquetipo TEXT NOT NULL,
    inspiracion TEXT NOT NULL DEFAULT '',
    descripcion TEXT NOT NULL DEFAULT '',
    es_semilla BOOLEAN NOT NULL DEFAULT FALSE,
    definicion_json JSONB NOT NULL,
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL
);

CREATE TABLE IF NOT EXISTS orquestador.corridas_empresa (
    id TEXT PRIMARY KEY,
    empresa_id TEXT NOT NULL,
    task_id TEXT NOT NULL,
    objetivo TEXT NOT NULL,
    escala TEXT NOT NULL DEFAULT 'estudio',
    modo_ceo BOOLEAN NOT NULL DEFAULT FALSE,
    origen_corrida_id TEXT NOT NULL DEFAULT '',
    propuesta_seleccionada INTEGER NOT NULL DEFAULT 1,
    status TEXT NOT NULL DEFAULT 'pendiente',
    depto_activo TEXT NOT NULL DEFAULT '',
    version_usd TEXT NOT NULL DEFAULT 'v0.1',
    expediente_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    eventos_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    entregables_json JSONB NOT NULL DEFAULT '[]'::jsonb,
    created DOUBLE PRECISION NOT NULL,
    updated DOUBLE PRECISION NOT NULL
);

CREATE INDEX IF NOT EXISTS corridas_empresa_emp_idx ON orquestador.corridas_empresa (empresa_id, created DESC);

-- =========================================================================
-- Esquema derivado (búsqueda híbrida FTS 'simple' + 'spanish' + HNSW RRF): memoria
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
    embedding vector(768),
    tsv tsvector GENERATED ALWAYS AS (
        setweight(to_tsvector('simple', coalesce(ruta, '') || ' ' || coalesce(simbolo, '')), 'A') ||
        setweight(to_tsvector('simple', coalesce(texto, '')), 'B') ||
        setweight(to_tsvector('spanish', coalesce(texto, '')), 'C')
    ) STORED,
    UNIQUE (proyecto, ambito, ruta, linea_inicio, sha256)
);

CREATE TABLE IF NOT EXISTS memoria.consultas (
    sha256 TEXT PRIMARY KEY,
    modelo TEXT NOT NULL,
    embedding vector(768) NOT NULL,
    created DOUBLE PRECISION NOT NULL DEFAULT 0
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

-- =========================================================================
-- Privilegio mínimo para el rol IAM de runtime (auditoría estrictamente append-only)
-- =========================================================================
DO $$
DECLARE
    rol_runtime TEXT := 'or27-control-broker@or27-lab-2026.iam';
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = rol_runtime) THEN
        EXECUTE format('REVOKE ALL ON ALL TABLES IN SCHEMA orquestador, memoria FROM %I', rol_runtime);
        EXECUTE format('GRANT USAGE ON SCHEMA orquestador, memoria TO %I', rol_runtime);
        EXECUTE format('GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA orquestador, memoria TO %I', rol_runtime);

        -- Tablas operativas: CRUD normal
        EXECUTE format(
            'GRANT SELECT, INSERT, UPDATE, DELETE ON '
            'orquestador.tasks, orquestador.messages, orquestador.turns, '
            'orquestador.snapshots, orquestador.snapshot_revisions, '
            'orquestador.decisions, orquestador.jobs, '
            'orquestador.virtual_api_keys, '
            'orquestador.biblioteca_departamental, orquestador.empresas_gemelas, orquestador.corridas_empresa, '
            'memoria.chunks, memoria.consultas, memoria.meta TO %I',
            rol_runtime
        );

        -- Tablas de auditoría / replay: estrictamente append-only (sin DELETE ni mutación de payload)
        EXECUTE format('GRANT SELECT, INSERT ON orquestador.schema_migrations TO %I', rol_runtime);
        EXECUTE format('GRANT SELECT, INSERT ON orquestador.event_log TO %I', rol_runtime);
        EXECUTE format('GRANT SELECT, INSERT ON orquestador.cost_ledger TO %I', rol_runtime);
        EXECUTE format('GRANT SELECT, INSERT ON orquestador.credential_audit_log TO %I', rol_runtime);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE (calidad) ON orquestador.events TO %I', rol_runtime);
        EXECUTE format('GRANT SELECT, INSERT, UPDATE (event_id) ON orquestador.captures TO %I', rol_runtime);
    END IF;
END
$$;
