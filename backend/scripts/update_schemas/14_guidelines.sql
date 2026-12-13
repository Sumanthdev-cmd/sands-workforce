CREATE TABLE IF NOT EXISTS guideline_documents (
    id uuid PRIMARY KEY,
    organization_id uuid NOT NULL REFERENCES organizations(id),
    title varchar(180) NOT NULL,
    file_name varchar(255) NOT NULL,
    content_type varchar(160) NOT NULL,
    storage_bucket text NOT NULL,
    storage_key text NOT NULL UNIQUE,
    uploaded_by_user_id uuid NOT NULL REFERENCES users(id),
    uploaded_at timestamptz NOT NULL DEFAULT now(),
    deleted_by_user_id uuid REFERENCES users(id),
    deleted_at timestamptz
);

CREATE INDEX IF NOT EXISTS ix_guideline_documents_visible
    ON guideline_documents (organization_id, uploaded_at DESC)
    WHERE deleted_at IS NULL;
