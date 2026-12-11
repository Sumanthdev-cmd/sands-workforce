CREATE TABLE IF NOT EXISTS outlet_accounts_assignments (
 id uuid PRIMARY KEY,
 organization_id uuid NOT NULL REFERENCES organizations(id),
 outlet_id uuid NOT NULL REFERENCES outlets(id),
 employee_id uuid NOT NULL REFERENCES employees(id),
 starts_on date NOT NULL,
 ends_on date,
 assigned_by_user_id uuid NOT NULL REFERENCES users(id),
 created_at timestamptz NOT NULL DEFAULT now(),
 CHECK (ends_on IS NULL OR ends_on >= starts_on)
);
-- next statement
CREATE UNIQUE INDEX IF NOT EXISTS ix_outlet_accounts_current
 ON outlet_accounts_assignments (organization_id,outlet_id) WHERE ends_on IS NULL;
-- next statement
CREATE INDEX IF NOT EXISTS ix_outlet_accounts_employee
 ON outlet_accounts_assignments (organization_id,employee_id,starts_on);
-- next statement
ALTER TABLE account_sheet_verification_items ADD COLUMN IF NOT EXISTS outlet_id uuid REFERENCES outlets(id);
-- next statement
CREATE TABLE IF NOT EXISTS outlet_daily_sales (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 outlet_id uuid NOT NULL REFERENCES outlets(id),
 sale_date date NOT NULL,
 assignment_id uuid NOT NULL REFERENCES outlet_accounts_assignments(id),
 pos_amount numeric(14,2) NOT NULL CHECK(pos_amount>=0),
 parcel_amount numeric(14,2) NOT NULL CHECK(parcel_amount>=0),
 entered_by_user_id uuid NOT NULL REFERENCES users(id),
 entered_at timestamptz NOT NULL DEFAULT now(),
 version integer NOT NULL DEFAULT 1 CHECK(version>0),
 verified_by_user_id uuid REFERENCES users(id),
 verified_at timestamptz,
 CHECK ((verified_by_user_id IS NULL) = (verified_at IS NULL)),
 PRIMARY KEY(organization_id,outlet_id,sale_date)
);
-- next statement
CREATE TABLE IF NOT EXISTS outlet_sales_deadline_alerts (
 organization_id uuid NOT NULL REFERENCES organizations(id),
 outlet_id uuid NOT NULL REFERENCES outlets(id),
 sale_date date NOT NULL,
 stage text NOT NULL CHECK(stage IN ('NOT_ENTERED','NOT_CONFIRMED')),
 queued_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(organization_id,outlet_id,sale_date,stage)
);
-- next statement
CREATE TABLE IF NOT EXISTS outlet_sales_corrections (
 id uuid PRIMARY KEY,
 organization_id uuid NOT NULL,
 outlet_id uuid NOT NULL,
 sale_date date NOT NULL,
 base_version integer NOT NULL,
 original_pos numeric(14,2) NOT NULL,
 original_parcel numeric(14,2) NOT NULL,
 original_verified_by uuid NOT NULL REFERENCES users(id),
 original_verified_at timestamptz NOT NULL,
 proposed_pos numeric(14,2) NOT NULL CHECK(proposed_pos>=0),
 proposed_parcel numeric(14,2) NOT NULL CHECK(proposed_parcel>=0),
 reason text NOT NULL CHECK(length(btrim(reason))>0),
 requested_by uuid NOT NULL REFERENCES users(id),
 requested_at timestamptz NOT NULL DEFAULT now(),
 status text NOT NULL DEFAULT 'PENDING' CHECK(status IN ('PENDING','APPROVED','REJECTED')),
 reviewed_by uuid REFERENCES users(id),
 reviewed_at timestamptz,
 review_reason text,
 FOREIGN KEY(organization_id,outlet_id,sale_date) REFERENCES outlet_daily_sales(organization_id,outlet_id,sale_date),
 CHECK ((status='PENDING' AND reviewed_by IS NULL AND reviewed_at IS NULL) OR
 (status<>'PENDING' AND reviewed_by IS NOT NULL AND reviewed_at IS NOT NULL AND reviewed_by<>requested_by)),
 CHECK (status<>'REJECTED' OR length(btrim(coalesce(review_reason,'')))>0)
);
-- next statement
CREATE UNIQUE INDEX IF NOT EXISTS ix_outlet_sales_pending_correction
 ON outlet_sales_corrections(organization_id,outlet_id,sale_date) WHERE status='PENDING';
