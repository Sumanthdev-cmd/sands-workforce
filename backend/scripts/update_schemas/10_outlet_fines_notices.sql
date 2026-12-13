ALTER TABLE legal_cases
    ADD COLUMN IF NOT EXISTS outlet_id uuid REFERENCES outlets(id),
    ADD COLUMN IF NOT EXISTS fine_amount numeric(14,2),
    ADD COLUMN IF NOT EXISTS issued_on date;
-- next statement
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'legal_cases'::regclass AND conname = 'ck_legal_case_issuance'
    ) THEN
        ALTER TABLE legal_cases ADD CONSTRAINT ck_legal_case_issuance CHECK (
            (kind NOT IN ('FINE', 'NOTICE') OR (outlet_id IS NOT NULL AND issued_on IS NOT NULL))
            AND CASE WHEN kind = 'FINE'
                THEN fine_amount IS NOT NULL AND fine_amount > 0
                ELSE fine_amount IS NULL
            END
        );
    END IF;
END
$$;
-- next statement
CREATE INDEX IF NOT EXISTS ix_legal_cases_org_outlet_kind
    ON legal_cases (organization_id, outlet_id, kind);
