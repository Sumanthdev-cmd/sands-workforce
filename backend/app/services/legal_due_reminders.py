"""Queue deadline notifications for open fines and notices."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text

from app.db.session import SessionLocal
from app.services.notification_service import queue_role_notifications

DUE_RECORDS = """
    SELECT c.id, c.organization_id, c.code, c.title, c.kind, c.due_date,
           o.timezone, outlet.name AS outlet_name
    FROM legal_cases c
    JOIN organizations o ON o.id = c.organization_id
    LEFT JOIN outlets outlet ON outlet.id = c.outlet_id
        AND outlet.organization_id = c.organization_id
    WHERE c.kind IN ('FINE','NOTICE') AND c.status <> 'CLOSED'
      AND c.due_date <= :latest
    ORDER BY c.due_date, c.id
    FOR UPDATE OF c SKIP LOCKED
"""


def reminder_stage(days_left):
    if days_left < 0:
        return "OVERDUE"
    if days_left == 0:
        return "TODAY"
    if days_left <= 7:
        return "UPCOMING"
    return None


def run(now=None):
    now = now or datetime.now(timezone.utc)
    queued = 0
    with SessionLocal() as db:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(717410324)")):
            return 0

        # A local calendar may already be on the following UTC date.
        rows = db.execute(text(DUE_RECORDS), {"latest": now.date() + timedelta(days=8)}).mappings()
        for row in rows:
            try:
                zone = ZoneInfo(row["timezone"] or "Asia/Kolkata")
            except ZoneInfoNotFoundError:
                zone = ZoneInfo("Asia/Kolkata")
            due_date = row["due_date"]
            stage = reminder_stage((due_date - now.astimezone(zone).date()).days)
            if stage is None:
                continue

            label = "Fine payment" if row["kind"] == "FINE" else "Notice response"
            timing = {"UPCOMING": "due soon", "TODAY": "due today", "OVERDUE": "overdue"}[stage]
            outlet = f"\nOutlet: {row['outlet_name']}" if row["outlet_name"] else ""
            queued += queue_role_notifications(
                db,
                organization_id=row["organization_id"],
                role_codes={"ADMIN", "MD"},
                title=f"{label} {timing}",
                body=f"{row['code']} — {row['title']}{outlet}\nDue date: {due_date:%d/%m/%Y}",
                dedupe_prefix=f"legal-due:{row['id']}:{row['kind']}:{due_date}:{stage}",
                route=f"/module/legal-cases?case={row['id']}",
                module="legal-cases",
                event="LEGAL_DUE_REMINDER",
                entity_id=row["id"],
            )
        db.commit()
    return queued


if __name__ == "__main__":
    print(f"Queued {run()} fine and notice due-date reminder(s).")
