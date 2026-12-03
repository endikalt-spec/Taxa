CREATE TABLE telegram_pending_question (
    user_id BIGINT PRIMARY KEY,
    question TEXT NOT NULL CHECK (length(question) BETWEEN 1 AND 1000),
    expires_at TIMESTAMPTZ NOT NULL DEFAULT (now() + interval '15 minutes')
);

CREATE INDEX chunk_lexical_idx ON chunk USING gin (to_tsvector('simple', text_he));
