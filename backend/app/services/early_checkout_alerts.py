from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select, text

from app.models import Role, User, user_roles
from app.services.notification_service import queue_user_notification


def _shift_end(day, start, end, zone):
    end_day = day + timedelta(days=1) if end <= start else day
    return datetime.combine(end_day, end, tzinfo=zone)


def _saved_shift_end(database, organization_id, attendance_id, *, vendor=False):
    # Shift snapshots are available on deployments with Workday Recovery installed.
    table = "vendor_shift_recovery" if vendor else "workday_shift_recovery"
    if database.scalar(text("SELECT to_regclass(:name)"), {"name": table}) is None:
        return None
    return database.scalar(
        text(f"SELECT scheduled_checkout_at FROM {table} WHERE attendance_id=:id AND organization_id=:org"),
        {"id": attendance_id, "org": organization_id},
    )


def _notify(database, *, organization_id, attendance_id, person, kind, checkout, end, zone):
    if checkout.tzinfo is None:
        checkout = checkout.replace(tzinfo=timezone.utc)
    checkout = checkout.astimezone(zone)
    end = end.astimezone(zone)
    if checkout >= end:
        return

    recipients = database.scalars(
        select(User.id)
        .join(user_roles, User.id == user_roles.c.user_id)
        .join(Role, Role.id == user_roles.c.role_id)
        .where(
            User.organization_id == organization_id,
            User.is_active.is_(True),
            Role.organization_id == organization_id,
            Role.is_active.is_(True),
            Role.code.in_(("ADMIN", "GM", "MD")),
        )
        .distinct()
    ).all()
    for recipient_id in recipients:
        queue_user_notification(
            database,
            organization_id=organization_id,
            recipient_user_id=recipient_id,
            title="Early checkout",
            body=f"{person} checked out at {checkout:%d %b %Y %I:%M:%S %p}. "
                 f"Scheduled shift end: {end:%d %b %Y %I:%M %p} ({zone.key}).",
            dedupe_key=f"early-checkout:{kind}:{attendance_id}:{recipient_id}",
            route="/module/attendance",
            module="attendance",
            event="EARLY_CHECKOUT",
            entity_id=attendance_id,
            extra_payload={
                "attendance_kind": kind,
                "checkout_at": checkout.isoformat(),
                "scheduled_checkout_at": end.isoformat(),
            },
        )


def notify_employee_checkout(database, user, employee, attendance, assignment, zone):
    end = _saved_shift_end(database, user.organization_id, attendance.id)
    if end is None:
        end = _shift_end(attendance.attendance_date, assignment.shift_start_time, assignment.shift_end_time, zone)
    _notify(
        database, organization_id=user.organization_id, attendance_id=attendance.id,
        person=f"{employee.full_name} ({user.employee_code})", kind="employee",
        checkout=attendance.check_out_at, end=end, zone=zone,
    )


def notify_vendor_checkout(database, context, attendance_id, day, checkout, outlet_name):
    zone = ZoneInfo(database.scalar(
        text("SELECT timezone FROM organizations WHERE id=:org"), {"org": context.organization_id},
    ) or "Asia/Kolkata")
    end = _saved_shift_end(database, context.organization_id, attendance_id, vendor=True)
    if end is None:
        if database.scalar(text("SELECT to_regclass('vendor_workday_shifts')")) is None:
            return
        shift = database.execute(
            text("""SELECT shift_start_time, shift_end_time FROM vendor_workday_shifts
                    WHERE organization_id=:org AND vendor_id=:vendor"""),
            {"org": context.organization_id, "vendor": context.vendor_id},
        ).mappings().first()
        if shift is None:
            return
        end = _shift_end(day, shift["shift_start_time"], shift["shift_end_time"], zone)
    _notify(
        database, organization_id=context.organization_id, attendance_id=attendance_id,
        person=f"{context.vendor_name} ({context.vendor_code}) at {outlet_name}", kind="vendor",
        checkout=checkout, end=end, zone=zone,
    )
