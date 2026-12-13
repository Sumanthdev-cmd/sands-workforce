ALTER TABLE legal_cases ADD COLUMN IF NOT EXISTS due_date date;
-- next statement
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conrelid = 'legal_cases'::regclass AND conname = 'ck_legal_case_due_date'
    ) THEN
        ALTER TABLE legal_cases ADD CONSTRAINT ck_legal_case_due_date CHECK (
            due_date IS NULL OR (kind IN ('FINE','NOTICE') AND issued_on IS NOT NULL AND due_date >= issued_on)
        );
    END IF;
END
$$;
-- next statement
CREATE INDEX IF NOT EXISTS ix_legal_cases_open_issuance_due
    ON legal_cases (due_date, id)
    WHERE kind IN ('FINE','NOTICE') AND status <> 'CLOSED' AND due_date IS NOT NULL;
