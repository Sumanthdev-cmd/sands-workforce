CREATE TABLE IF NOT EXISTS legal_cases (
 id uuid PRIMARY KEY,organization_id uuid NOT NULL REFERENCES organizations(id),
 code varchar(40) NOT NULL,title varchar(200) NOT NULL,kind varchar(30) NOT NULL,
 reference_number varchar(150) NOT NULL DEFAULT '',authority varchar(250) NOT NULL DEFAULT '',
 parties text NOT NULL DEFAULT '',related_record varchar(250) NOT NULL DEFAULT '',
 lawyer_name varchar(150) NOT NULL DEFAULT '',lawyer_phone varchar(50) NOT NULL DEFAULT '',
 notes text NOT NULL DEFAULT '',status varchar(30) NOT NULL DEFAULT 'OPEN',version integer NOT NULL DEFAULT 1,
 created_by_user_id uuid NOT NULL REFERENCES users(id),created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now(),
 UNIQUE(organization_id,code)
);
CREATE TABLE IF NOT EXISTS legal_hearings (
 id uuid PRIMARY KEY,organization_id uuid NOT NULL REFERENCES organizations(id),case_id uuid NOT NULL REFERENCES legal_cases(id),
 hearing_date date NOT NULL,hearing_time time NOT NULL,timezone varchar(80) NOT NULL,
 venue varchar(300) NOT NULL DEFAULT '',notes text NOT NULL DEFAULT '',outcome text NOT NULL DEFAULT '',
 status varchar(30) NOT NULL DEFAULT 'SCHEDULED',version integer NOT NULL DEFAULT 1,reminder_version integer NOT NULL DEFAULT 1,
 created_by_user_id uuid NOT NULL REFERENCES users(id),created_at timestamptz NOT NULL DEFAULT now(),updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_legal_hearings_due ON legal_hearings(status,hearing_date);
CREATE TABLE IF NOT EXISTS legal_case_audit (
 id uuid PRIMARY KEY,organization_id uuid NOT NULL REFERENCES organizations(id),case_id uuid NOT NULL REFERENCES legal_cases(id),
 actor_id uuid NOT NULL REFERENCES users(id),action varchar(50) NOT NULL,details jsonb NOT NULL,created_at timestamptz NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS legal_hearing_reminders (
 hearing_id uuid NOT NULL REFERENCES legal_hearings(id),hearing_version integer NOT NULL,
 recipient_id uuid NOT NULL REFERENCES users(id),stage varchar(20) NOT NULL,created_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(hearing_id,hearing_version,recipient_id,stage)
);
