CREATE TABLE IF NOT EXISTS document_renewal_requests (
 document_id uuid PRIMARY KEY REFERENCES document_records(id),
 organization_id uuid NOT NULL REFERENCES organizations(id),
 source_type varchar(30) NOT NULL,source_id uuid NOT NULL,category varchar(60) NOT NULL,
 old_expiry date NOT NULL,new_expiry date NOT NULL,
 created_by_user_id uuid NOT NULL REFERENCES users(id),created_at timestamptz NOT NULL DEFAULT now(),
 completed_at timestamptz,completed_by_user_id uuid REFERENCES users(id)
);
CREATE TABLE IF NOT EXISTS document_renewal_history (
 id uuid PRIMARY KEY,organization_id uuid NOT NULL REFERENCES organizations(id),
 previous_document_id uuid NOT NULL REFERENCES document_records(id),new_document_id uuid NOT NULL REFERENCES document_records(id),
 renewed_by_user_id uuid NOT NULL REFERENCES users(id),renewed_at timestamptz NOT NULL DEFAULT now()
);
