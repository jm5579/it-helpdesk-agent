-- The knowledge base. Readers see an article (and its chunks) only when one of its groups is in
-- app.current_groups(). article_groups is itself filtered, so the other two policies only need
-- to ask whether any visible group row exists.

CREATE TABLE kb.articles (
    id         text PRIMARY KEY CHECK (id ~ '^KB-[0-9]{4}$'),
    title      text NOT NULL,
    category   text NOT NULL,
    body       text NOT NULL,
    updated_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE kb.article_groups (
    article_id text NOT NULL REFERENCES kb.articles (id) ON DELETE CASCADE,
    group_path text NOT NULL,
    PRIMARY KEY (article_id, group_path)
);

CREATE TABLE kb.chunks (
    id         bigserial PRIMARY KEY,
    article_id text NOT NULL REFERENCES kb.articles (id) ON DELETE CASCADE,
    ordinal    integer NOT NULL,
    heading    text NOT NULL,
    text       text NOT NULL,
    embedding  vector(384) NOT NULL,
    tsv        tsvector NOT NULL,
    UNIQUE (article_id, ordinal)
);

CREATE INDEX chunks_embedding_hnsw ON kb.chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX chunks_tsv_gin ON kb.chunks USING gin (tsv);

ALTER TABLE kb.articles ENABLE ROW LEVEL SECURITY;
ALTER TABLE kb.articles FORCE ROW LEVEL SECURITY;
ALTER TABLE kb.article_groups ENABLE ROW LEVEL SECURITY;
ALTER TABLE kb.article_groups FORCE ROW LEVEL SECURITY;
ALTER TABLE kb.chunks ENABLE ROW LEVEL SECURITY;
ALTER TABLE kb.chunks FORCE ROW LEVEL SECURITY;

GRANT USAGE ON SCHEMA kb TO kb_reader;
GRANT SELECT ON kb.articles, kb.article_groups, kb.chunks TO kb_reader;

CREATE POLICY ag_visible ON kb.article_groups FOR SELECT TO kb_reader
    USING (group_path = ANY (app.current_groups()));

CREATE POLICY articles_visible ON kb.articles FOR SELECT TO kb_reader
    USING (EXISTS (SELECT 1 FROM kb.article_groups g WHERE g.article_id = articles.id));

CREATE POLICY chunks_visible ON kb.chunks FOR SELECT TO kb_reader
    USING (EXISTS (SELECT 1 FROM kb.article_groups g WHERE g.article_id = chunks.article_id));
