"""Outlet compliance document replacement and renewal reminders."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import HTTPException
from sqlalchemy import select, text

from app.db.session import SessionLocal
from app.models import DocumentRecord, Outlet
from app.services.notification_service import queue_role_notifications
from app.services.storage_service import get_s3_client

LABELS = {
    "OUTLET_EXCISE_LICENSE": "Excise Licence",
    "OUTLET_BLUEPRINT": "Blueprint / Approved Plan",
}
CURRENT_STATUSES = ("ACTIVE", "VERIFIED")


def is_outlet_renewal_document(document):
    return document.owner_type == "OUTLET" and document.category in LABELS


def complete_outlet_document(database, user, document, etag):
    """Verify the uploaded object and replace the current record atomically."""
    outlet = database.scalar(
        select(Outlet).where(
            Outlet.organization_id == user.organization_id,
            Outlet.id == document.owner_id,
        ).with_for_update()
    )
    if outlet is None:
        raise HTTPException(404, "The outlet for this document could not be found.")

    # document-upload-retry-v1
    database.refresh(document, with_for_update=True)
    if document.status in (*CURRENT_STATUSES, "SUPERSEDED"):
        return document
    if document.status != "UPLOAD_PENDING":
        raise HTTPException(409, "Only pending uploads can be completed.")

    try:
        stored = get_s3_client().head_object(Bucket=document.s3_bucket, Key=document.s3_key)
    except Exception as exc:
        raise HTTPException(409, "Upload could not be verified. Try again after the file has uploaded.") from exc
    if document.file_size is not None and stored.get("ContentLength") != document.file_size:
        raise HTTPException(422, "Uploaded file size does not match.")

    previous = database.scalars(
        select(DocumentRecord).where(
            DocumentRecord.organization_id == user.organization_id,
            DocumentRecord.owner_type == "OUTLET",
            DocumentRecord.owner_id == outlet.id,
            DocumentRecord.category == document.category,
            DocumentRecord.status.in_(CURRENT_STATUSES),
        ).order_by(DocumentRecord.created_at.desc(), DocumentRecord.id.desc())
    ).all()

    document.etag = stored.get("ETag", "").strip('"') or etag
    if previous and (previous[0].created_at, previous[0].id) > (document.created_at, document.id):
        document.status = "SUPERSEDED"
    else:
        for existing in previous:
            existing.status = "SUPERSEDED"
        document.status = "ACTIVE"
        if document.category == "OUTLET_BLUEPRINT":
            outlet.blueprint_document_id = document.id
        elif document.expiry_date is not None:
            outlet.excise_expiry_date = document.expiry_date
    database.commit()
    database.refresh(document)
    return document


def reminder_stage(days_left, lead_days):
    if days_left < 0:
        return "EXPIRED"
    if days_left == 0:
        return "TODAY"
    if days_left <= lead_days:
        return "UPCOMING"
    return None


def run(now=None):
    now = now or datetime.now(timezone.utc)
    queued = 0
    with SessionLocal() as database:
        if not database.scalar(text("SELECT pg_try_advisory_xact_lock(717410323)")):
            return 0
        rows = database.execute(text("""
            SELECT outlet.id, outlet.organization_id, outlet.code, outlet.name, org.timezone,
                   doc.id AS document_id, kinds.category,
                   CASE WHEN kinds.category = 'OUTLET_EXCISE_LICENSE'
                        THEN coalesce(outlet.excise_expiry_date, doc.expiry_date)
                        ELSE doc.expiry_date END AS expiry_date,
                   coalesce(doc.alert_days_before, 30) AS lead_days
            FROM outlets outlet
            JOIN organizations org ON org.id = outlet.organization_id
            CROSS JOIN (VALUES ('OUTLET_BLUEPRINT'), ('OUTLET_EXCISE_LICENSE')) AS kinds(category)
            LEFT JOIN LATERAL (
                SELECT d.id, d.expiry_date, d.alert_days_before
                FROM document_records d
                WHERE d.organization_id = outlet.organization_id AND d.owner_id = outlet.id
                  AND d.owner_type = 'OUTLET' AND d.category = kinds.category
                  AND d.status IN ('ACTIVE', 'VERIFIED')
                ORDER BY d.created_at DESC, d.id DESC
                LIMIT 1
            ) doc ON true
            WHERE outlet.is_active = true
        """)).mappings()
        for row in rows:
            if row["expiry_date"] is None:
                continue
            try:
                zone = ZoneInfo(row["timezone"] or "Asia/Kolkata")
            except ZoneInfoNotFoundError:
                zone = ZoneInfo("Asia/Kolkata")
            expires = row["expiry_date"]
            stage = reminder_stage((expires - now.astimezone(zone).date()).days, row["lead_days"])
            if stage is None:
                continue
            category = row["category"]
            label = LABELS[category]
            timing = {"UPCOMING": "expires soon", "TODAY": "expires today", "EXPIRED": "expired"}[stage]
            queued += queue_role_notifications(
                database, organization_id=row["organization_id"], role_codes={"ADMIN", "MD"},
                title=f"{label} {timing}",
                body=f"{row['code']} — {row['name']}\nExpiry date: {expires:%d/%m/%Y}",
                dedupe_prefix=f"outlet-renewal:{row['id']}:{category}:{row['document_id']}:{expires}:{stage}",
                route=f"/module/outlets?outlet={row['id']}&renew={category}",
                module="outlets", event="OUTLET_DOCUMENT_RENEWAL", entity_id=row["id"],
            )
        database.commit()
    return queued


if __name__ == "__main__":
    print(f"Queued {run()} outlet document reminder(s).")
