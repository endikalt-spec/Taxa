CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE source (
    id          BIGSERIAL PRIMARY KEY,
    slug        TEXT NOT NULL UNIQUE,
    title_he    TEXT NOT NULL,
    base_url    TEXT NOT NULL
);

CREATE TABLE document (
    id           BIGSERIAL PRIMARY KEY,
    source_id    BIGINT NOT NULL REFERENCES source(id),
    kind         TEXT NOT NULL CHECK (kind IN ('law', 'regulation', 'circular', 'ruling', 'case')),
    title_he     TEXT NOT NULL,
    external_id  TEXT,
    url          TEXT NOT NULL,
    raw_sha256   TEXT NOT NULL,
    fetched_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source_id, url)
);

-- Узел иерархии закона: חלק / פרק / סימן / סעיף / תת־סעיף
CREATE TABLE provision (
    id          BIGSERIAL PRIMARY KEY,
    document_id BIGINT NOT NULL REFERENCES document(id) ON DELETE CASCADE,
    parent_id   BIGINT REFERENCES provision(id) ON DELETE CASCADE,
    level       TEXT NOT NULL CHECK (level IN ('part', 'chapter', 'sign', 'section', 'subsection')),
    number_he   TEXT,
    number_sort INTEGER,
    anchor      TEXT,
    title_he    TEXT,
    path_he     TEXT NOT NULL,
    ordinal     INTEGER NOT NULL
);

CREATE INDEX provision_document_idx ON provision (document_id);
CREATE INDEX provision_parent_idx ON provision (parent_id);

-- Редакция статьи. valid_to IS NULL означает действующую редакцию.
CREATE TABLE provision_version (
    id           BIGSERIAL PRIMARY KEY,
    provision_id BIGINT NOT NULL REFERENCES provision(id) ON DELETE CASCADE,
    text_he      TEXT NOT NULL,
    valid_from   DATE NOT NULL,
    valid_to     DATE,
    amended_by   TEXT,
    source_ref   TEXT NOT NULL,
    CHECK (valid_to IS NULL OR valid_to > valid_from)
);

CREATE INDEX provision_version_period_idx ON provision_version (provision_id, valid_from, valid_to);

CREATE TABLE citation (
    id               BIGSERIAL PRIMARY KEY,
    from_provision   BIGINT NOT NULL REFERENCES provision(id) ON DELETE CASCADE,
    kind             TEXT NOT NULL CHECK (kind IN ('internal', 'external')),
    target_raw       TEXT NOT NULL,
    surface_text     TEXT NOT NULL
);

CREATE INDEX citation_from_idx ON citation (from_provision);

CREATE TABLE chunk (
    id             BIGSERIAL PRIMARY KEY,
    version_id     BIGINT NOT NULL REFERENCES provision_version(id) ON DELETE CASCADE,
    text_he        TEXT NOT NULL,
    path_he        TEXT NOT NULL,
    valid_from     DATE NOT NULL,
    valid_to       DATE,
    dense          vector(1024),
    sparse         JSONB
);

CREATE INDEX chunk_period_idx ON chunk (valid_from, valid_to);
CREATE INDEX chunk_trgm_idx ON chunk USING gin (text_he gin_trgm_ops);
