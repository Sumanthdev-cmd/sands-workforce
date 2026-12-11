# Mobile schema setup

The deployed mobile additions were installed outside the historical Alembic
chain. The public source includes their setup here so they are not lost.

For a **separate development database**, after the Alembic migrations:

1. Apply `mobile_tracking_schema.sql` using your PostgreSQL client.
2. From `backend`, with your local environment configured, create the two push
   tables from the existing definitions:

```bash
python -c "from app.db.session import engine; from app.services.mobile_push_store import metadata; metadata.create_all(engine)"
```

The SQL comes from the mobile tracking installer. The push metadata owns only
`mobile_push_installations` and `mobile_push_deliveries`; projections of other
application tables use a different metadata object.

These steps are documented for reconstruction. A full migration rehearsal on a
new PostgreSQL database has not been performed for this source publication.
Do not run setup commands against a live database merely to browse this project.

## Later workforce updates

After mobile setup, apply SQL files in update_schemas/ in numeric order to a
development database. These preserve installer schema additions outside Alembic.
See [update notes](../../docs/UPDATES_2026_10_24.md).

The December 8 scripts include the legal register, document renewal history,
outlet fines and notices, legal due dates, and four-decimal Box Loading rates.
Apply the matching scripts before running the updated backend. The
[Lightsail systemd units](../../updates/2026-12-08/systemd) run the hearing,
fine/notice, and outlet document reminder jobs every five minutes on the
existing SandS Lightsail layout.

The December 11 outlet accounts update adds assignment history, daily POS and
parcel sales, secretary confirmation, and audited correction requests. Apply
`13_outlet_accounts_daily_sales.sql` before starting the updated backend.
Install the matching `sands-outlet-accounts.service` and timer from the systemd
directory for overdue submission and verification alerts on the Lightsail host.
