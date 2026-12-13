"""Outlet assignment, sheet scope and daily sales workflows."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import text
from app.db.session import SessionLocal
from app.services.notification_service import queue_role_notifications, queue_user_notification

MANAGER = "ACCOUNTS_MANAGER"
SECRETARY = "ACCOUNTS_SECRETARY"
READ_ALL = {"ADMIN", "GM", "MD", SECRETARY}
VIEW = READ_ALL | {MANAGER}
ASSIGNED = """a.starts_on <= :day AND (a.ends_on IS NULL OR a.ends_on > :day)"""


def roles(db,user):
    return set(db.execute(text("""
        SELECT r.code FROM roles r JOIN user_roles ur ON ur.role_id=r.id
        WHERE ur.user_id=:uid
    """),{"uid":user.id}).scalars())


def require(db,user,allowed):
    result=roles(db,user)
    if not result.intersection(allowed):
        raise HTTPException(403,"Your role does not have access to outlet accounts.")
    return result


def local_day(zone, now=None):
    try:
        tz=ZoneInfo(zone or "Asia/Kolkata")
    except ZoneInfoNotFoundError:
        tz=ZoneInfo("Asia/Kolkata")
    return (now or datetime.now(timezone.utc)).astimezone(tz).date()


def today(user):
    return local_day(user.organization.timezone)


def manager_options(db,user):
    require(db,user,{"ADMIN"})
    return [dict(row) for row in db.execute(text("""
        SELECT DISTINCT e.id, concat_ws(' ',e.first_name,e.last_name) AS name,u.employee_code AS code
        FROM employees e JOIN users u ON u.id=e.user_id AND u.organization_id=e.organization_id
        JOIN user_roles ur ON ur.user_id=u.id JOIN roles r ON r.id=ur.role_id
        WHERE e.organization_id=:org AND e.employment_status='ACTIVE' AND u.is_active
          AND r.code='ACCOUNTS_MANAGER' AND (e.last_working_day IS NULL OR e.last_working_day>=:day)
        ORDER BY name,code,e.id
    """),{"org":user.organization_id,"day":today(user)}).mappings()]


def current_assignment(db,outlet):
    row=db.execute(text("""
        SELECT a.employee_id,concat_ws(' ',e.first_name,e.last_name) AS name,u.employee_code AS code
        FROM outlet_accounts_assignments a JOIN employees e ON e.id=a.employee_id AND e.organization_id=a.organization_id
        JOIN users u ON u.id=e.user_id AND u.organization_id=e.organization_id
        WHERE a.organization_id=:org AND a.outlet_id=:outlet AND a.ends_on IS NULL
    """),{"org":outlet.organization_id,"outlet":outlet.id}).mappings().first()
    return {"accounts_incharge_employee_id": row["employee_id"] if row else None,
            "accounts_incharge_name": row["name"] if row else None}


def assign(db,user,outlet,employee_id):
    # Serialise assignment changes with outlet writes and submission checks.
    db.execute(text("SELECT id FROM outlets WHERE organization_id=:org AND id=:outlet FOR UPDATE"),
        {"org":user.organization_id,"outlet":outlet.id})
    current=current_assignment(db,outlet)["accounts_incharge_employee_id"]
    if current==employee_id:
        return
    if employee_id is not None and not any(x["id"]==employee_id for x in manager_options(db,user)):
        raise HTTPException(422,"Select an active Accounts Manager from your organisation.")
    args={"org":user.organization_id,"outlet":outlet.id,"day":today(user),
          "employee":employee_id,"actor":user.id,"id":uuid4()}
    db.execute(text("""
        UPDATE outlet_accounts_assignments SET ends_on=:day
        WHERE organization_id=:org AND outlet_id=:outlet AND ends_on IS NULL
    """),args)
    if employee_id is not None:
        db.execute(text("""
            INSERT INTO outlet_accounts_assignments(id,organization_id,outlet_id,employee_id,starts_on,assigned_by_user_id)
            VALUES (:id,:org,:outlet,:employee,:day,:actor)
        """),args)


def assignment_for(db,user,outlet_id,day,lock=False):
    if lock:
        db.execute(text("SELECT id FROM outlets WHERE id=:outlet AND organization_id=:org FOR UPDATE"),
            {"outlet":outlet_id,"org":user.organization_id})
    return db.execute(text(f"""
        SELECT a.id,a.employee_id,o.name,o.code,e.user_id
        FROM outlet_accounts_assignments a JOIN outlets o ON o.id=a.outlet_id AND o.organization_id=a.organization_id
        JOIN employees e ON e.id=a.employee_id AND e.organization_id=a.organization_id
        WHERE a.organization_id=:org AND a.outlet_id=:outlet AND {ASSIGNED}
        ORDER BY a.created_at DESC LIMIT 1
    """),{"org":user.organization_id,"outlet":outlet_id,"day":day}).mappings().first()


def own_assignment(db,user,outlet_id,day):
    assignment=assignment_for(db,user,outlet_id,day,lock=True)
    if not assignment or assignment["user_id"]!=user.id:
        raise HTTPException(403,"This outlet is not assigned to your login for that date.")
    return assignment


def validate_sheet(db,user,item):
    if item.outlet_id:
        assignment=own_assignment(db,user,item.outlet_id,item.sheet_generated_on)
        item.sheet_name=f"{assignment['name']} ({assignment['code']})"
    else:
        matched=db.scalar(text("""SELECT id FROM outlets WHERE organization_id=:org
            AND (lower(btrim(name))=lower(btrim(:name)) OR lower(btrim(code))=lower(btrim(:name))
                 OR lower(btrim(name || ' (' || code || ')'))=lower(btrim(:name))) LIMIT 1"""),
            {"org":user.organization_id,"name":item.sheet_name})
        if matched:
            raise HTTPException(422,"Select the assigned outlet from the dropdown. Manual sheet names are for other records.")


def outlets_for_day(db,user,day):
    allowed=require(db,user,VIEW)
    sql=f"""SELECT o.id,o.name,o.code,a.employee_id,
        concat_ws(' ',e.first_name,e.last_name) AS manager_name, (e.user_id=:uid) AS is_assigned_to_me
        FROM outlet_accounts_assignments a JOIN outlets o ON o.id=a.outlet_id AND o.organization_id=a.organization_id
        JOIN employees e ON e.id=a.employee_id AND e.organization_id=a.organization_id
        WHERE a.organization_id=:org AND {ASSIGNED}"""
    if not allowed.intersection(READ_ALL):
        sql+=" AND e.user_id=:uid"
    return [dict(row) for row in db.execute(text(sql+" ORDER BY o.name,o.code"),{
        "org":user.organization_id,"uid":user.id,"day":day}).mappings()]


def list_sales(db,user,day):
    options=outlets_for_day(db,user,day)
    rows=db.execute(text("""
        SELECT s.*, u.employee_code AS entered_by, v.employee_code AS verified_by, (s.entered_by_user_id=:uid) AS is_entered_by_me
        FROM outlet_daily_sales s JOIN users u ON u.id=s.entered_by_user_id
        LEFT JOIN users v ON v.id=s.verified_by_user_id
        WHERE s.organization_id=:org AND s.sale_date=:day
    """),{"org":user.organization_id,"day":day,"uid":user.id}).mappings()
    by_outlet={r["outlet_id"]:dict(r) for r in rows}
    corrections={}
    for row in db.execute(text("""
        SELECT c.*, u.employee_code AS requester_code, v.employee_code AS reviewer_code,
            w.employee_code AS original_verifier_code,
            concat_ws(' ',e.first_name,e.last_name) AS requester_name,
            concat_ws(' ',f.first_name,f.last_name) AS reviewer_name,
            (c.requested_by=:uid) AS requested_by_me
        FROM outlet_sales_corrections c JOIN users u ON u.id=c.requested_by
        LEFT JOIN users v ON v.id=c.reviewed_by
        LEFT JOIN users w ON w.id=c.original_verified_by
        LEFT JOIN employees e ON e.user_id=u.id AND e.organization_id=c.organization_id
        LEFT JOIN employees f ON f.user_id=v.id AND f.organization_id=c.organization_id
        WHERE c.organization_id=:org AND c.sale_date=:day
        ORDER BY c.requested_at DESC,c.id
    """),{"org":user.organization_id,"day":day,"uid":user.id}).mappings():
        corrections.setdefault(row["outlet_id"],[]).append(dict(row))
    return {"today":today(user),"items":[{**o,"sale":by_outlet.get(o["id"]),"corrections":corrections.get(o["id"],[])} for o in options]}


def submit_sale(db,user,payload):
    require(db,user,{MANAGER})
    if payload.sale_date>=today(user):
        raise HTTPException(422,"Enter a completed sale day (yesterday or earlier).")
    a=own_assignment(db,user,payload.outlet_id,payload.sale_date)
    params={**payload.model_dump(),"org":user.organization_id,"assignment":a["id"],"uid":user.id}
    if payload.expected_version and not db.scalar(text("""
        SELECT version FROM outlet_daily_sales WHERE organization_id=:org AND outlet_id=:outlet_id AND sale_date=:sale_date
    """),params):
        raise HTTPException(409,"Sale record no longer exists. Refresh.")

    result=db.execute(text("""
        INSERT INTO outlet_daily_sales(organization_id,outlet_id,sale_date,assignment_id,pos_amount,parcel_amount,entered_by_user_id)
        VALUES (:org,:outlet_id,:sale_date,:assignment,:pos_amount,:parcel_amount,:uid)
        ON CONFLICT (organization_id,outlet_id,sale_date) DO UPDATE SET
          pos_amount=excluded.pos_amount,parcel_amount=excluded.parcel_amount,assignment_id=excluded.assignment_id,
          entered_by_user_id=excluded.entered_by_user_id,entered_at=now(),version=outlet_daily_sales.version+1
        WHERE outlet_daily_sales.verified_at IS NULL AND outlet_daily_sales.version=:expected_version
        RETURNING version
    """),params).scalar()
    if result is None:
        raise HTTPException(409,"Sale record changed or was confirmed. Refresh before saving.")
    queue_role_notifications(db,organization_id=user.organization_id,role_codes={SECRETARY},
        title="Outlet sales ready for verification",body=f"{a['name']} ({a['code']}) — {payload.sale_date:%d/%m/%Y}",
        dedupe_prefix=f"outlet-sales:{payload.outlet_id}:{payload.sale_date}:v{result}",
        route=f"/module/sheet-verification?sale_date={payload.sale_date}",module="sheet-verification",event="OUTLET_SALES_SUBMITTED",entity_id=payload.outlet_id)
    db.commit()
    return {"message":"Sales saved and sent to Accounts Secretary."}


def confirm(db,user,outlet_id,day,version):
    require(db,user,{SECRETARY})
    result=db.execute(text("""
        UPDATE outlet_daily_sales SET verified_by_user_id=:uid,verified_at=now()
        WHERE organization_id=:org AND outlet_id=:outlet AND sale_date=:day
          AND verified_at IS NULL AND version=:version AND entered_by_user_id<>:uid RETURNING outlet_id
    """),{"org":user.organization_id,"uid":user.id,"outlet":outlet_id,"day":day,"version":version}).scalar()
    if not result:
        raise HTTPException(409,"Sale record changed, was already confirmed, or was entered by you. A different Accounts Secretary must confirm it.")
    db.commit()
    return {"message":"POS and parcel sales confirmed."}


def locked_sale(db,params):
    row=db.execute(text("""
        SELECT * FROM outlet_daily_sales
        WHERE organization_id=:org AND outlet_id=:outlet AND sale_date=:day FOR UPDATE
    """),params).mappings().first()
    if not row or not row["verified_at"]:
        raise HTTPException(409,"Only confirmed sales use correction requests. Refresh the register.")
    return row


def request_correction(db,user,outlet_id,day,p):
    require(db,user,{MANAGER})
    a=own_assignment(db,user,outlet_id,day)
    params={"org":user.organization_id,"outlet":outlet_id,"day":day,"uid":user.id,
            "id":uuid4(),"version":p.expected_version,"pos":p.pos_amount,"parcel":p.parcel_amount,"reason":p.reason.strip()}
    if not params["reason"]:
        raise HTTPException(422,"Enter a reason for the correction.")
    sale=locked_sale(db,params)
    if sale["version"]!=p.expected_version:
        raise HTTPException(409,"The amounts changed. Refresh before requesting a correction.")
    if sale["pos_amount"]==p.pos_amount and sale["parcel_amount"]==p.parcel_amount:
        raise HTTPException(422,"At least one amount must be different.")
    if db.scalar(text("""SELECT id FROM outlet_sales_corrections WHERE organization_id=:org
        AND outlet_id=:outlet AND sale_date=:day AND status='PENDING'"""),params):
        raise HTTPException(409,"A correction request is already awaiting review.")
    db.execute(text("""
        INSERT INTO outlet_sales_corrections(id,organization_id,outlet_id,sale_date,base_version,
            original_pos,original_parcel,original_verified_by,original_verified_at,proposed_pos,proposed_parcel,reason,requested_by)
        SELECT :id,organization_id,outlet_id,sale_date,version,pos_amount,parcel_amount,verified_by_user_id,verified_at,
            :pos,:parcel,:reason,:uid FROM outlet_daily_sales
        WHERE organization_id=:org AND outlet_id=:outlet AND sale_date=:day
    """),params)
    queue_role_notifications(db,organization_id=user.organization_id,role_codes={SECRETARY},
        exclude_user_ids={user.id},title="Outlet sales correction awaiting review",
        body=f"{a['name']} ({a['code']}) — {day:%d/%m/%Y}. Review the proposed correction.",
        dedupe_prefix=f"outlet-correction:{params['id']}",route=f"/module/sheet-verification?sale_date={day}",
        module="sheet-verification",event="OUTLET_CORRECTION_REQUESTED",entity_id=outlet_id)
    db.commit()
    return {"message":"Correction requested. Official sales remain unchanged until approved."}


def review_correction(db,user,outlet_id,day,correction_id,p):
    require(db,user,{SECRETARY})
    params={"org":user.organization_id,"outlet":outlet_id,"day":day,"uid":user.id,
            "id":correction_id,"status":"APPROVED" if p.approve else "REJECTED","reason":p.reason.strip()}
    if not p.approve and not params["reason"]:
        raise HTTPException(422,"Enter a reason for rejection.")
    sale=locked_sale(db,params)
    correction=db.execute(text("""
        SELECT * FROM outlet_sales_corrections WHERE id=:id AND organization_id=:org
        AND outlet_id=:outlet AND sale_date=:day FOR UPDATE
    """),params).mappings().first()
    if not correction or correction["status"]!="PENDING" or correction["requested_by"]==user.id:
        raise HTTPException(409,"Request is unavailable, already reviewed, or was submitted by you.")
    if correction["base_version"]!=sale["version"]:
        raise HTTPException(409,"Official amounts changed. Refresh the register.")
    if p.approve:
        db.execute(text("""
            UPDATE outlet_daily_sales SET pos_amount=:pos,parcel_amount=:parcel,version=version+1,
                verified_by_user_id=:uid,verified_at=now()
            WHERE organization_id=:org AND outlet_id=:outlet AND sale_date=:day
        """),{**params,"pos":correction["proposed_pos"],"parcel":correction["proposed_parcel"]})
    db.execute(text("""
        UPDATE outlet_sales_corrections SET status=:status,reviewed_by=:uid,reviewed_at=now(),review_reason=:reason
        WHERE id=:id AND organization_id=:org AND outlet_id=:outlet AND sale_date=:day
    """),params)
    args=dict(organization_id=user.organization_id,title=f"Outlet sales correction {params['status'].lower()}",
        body=f"Sale date {day:%d/%m/%Y}. Correction {params['status'].lower()}.",
        route=f"/module/sheet-verification?sale_date={day}",module="sheet-verification",
        event="OUTLET_CORRECTION_REVIEWED",entity_id=outlet_id)
    queue_user_notification(db,recipient_user_id=correction["requested_by"],dedupe_key=f"outlet-correction:{correction_id}:requester",**args)
    queue_role_notifications(db,role_codes={"ADMIN","GM","MD"},exclude_user_ids={correction["requested_by"],user.id},
        dedupe_prefix=f"outlet-correction:{correction_id}:management",**args)
    db.commit()
    return {"message":"Correction approved and official amounts updated." if p.approve else "Correction rejected. Official amounts unchanged."}


def run(now=None):
    now=now or datetime.now(timezone.utc)
    count=0
    with SessionLocal() as db:
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(717410325)")):
            return 0
        for org in db.execute(text("SELECT id,timezone FROM organizations")).mappings():
            last_due=local_day(org["timezone"],now)-timedelta(days=2)
            rows=db.execute(text("""
                SELECT a.outlet_id,o.name,o.code,a.employee_id,
                    concat_ws(' ',e.first_name,e.last_name) AS manager_name,
                    d.day::date AS sale_date,s.entered_at,s.verified_at
                FROM outlet_accounts_assignments a
                JOIN outlets o ON o.id=a.outlet_id AND o.organization_id=a.organization_id
                JOIN employees e ON e.id=a.employee_id AND e.organization_id=a.organization_id
                CROSS JOIN LATERAL generate_series(a.starts_on,least(:last_due,coalesce(a.ends_on-1,:last_due)),interval '1 day') AS d(day)
                LEFT JOIN outlet_daily_sales s ON s.organization_id=a.organization_id AND s.outlet_id=a.outlet_id AND s.sale_date=d.day::date
                WHERE a.organization_id=:org AND s.verified_at IS NULL
                  AND NOT EXISTS (
                      SELECT 1 FROM outlet_sales_deadline_alerts n
                      WHERE n.organization_id=a.organization_id AND n.outlet_id=a.outlet_id
                        AND n.sale_date=d.day::date
                        AND n.stage=CASE WHEN s.entered_at IS NULL THEN 'NOT_ENTERED' ELSE 'NOT_CONFIRMED' END
                  )
            """),{"org":org["id"],"last_due":last_due}).mappings()
            for row in rows:
                stage="NOT_ENTERED" if row["entered_at"] is None else "NOT_CONFIRMED"
                detail=f"Not entered by Accounts Manager {row['manager_name']}" if stage=="NOT_ENTERED" else "Entered by Accounts Manager; not yet confirmed by Accounts Secretary."
                queued=queue_role_notifications(db,organization_id=org["id"],role_codes={"ADMIN","GM","MD"},
                    title="Daily outlet sales overdue",body=f"{row['name']} ({row['code']}) — sale date {row['sale_date']:%d/%m/%Y}. {detail}",
                    dedupe_prefix=f"outlet-sales-overdue:{row['outlet_id']}:{row['sale_date']}:{stage}",
                    route=f"/module/sheet-verification?sale_date={row['sale_date']}",module="sheet-verification",event="OUTLET_SALES_OVERDUE",entity_id=row["outlet_id"])
                if queued:
                    db.execute(text("""
                        INSERT INTO outlet_sales_deadline_alerts(organization_id,outlet_id,sale_date,stage)
                        VALUES (:org,:outlet,:day,:stage) ON CONFLICT DO NOTHING
                    """),{"org":org["id"],"outlet":row["outlet_id"],"day":row["sale_date"],"stage":stage})
                    count+=queued
        db.commit()
    return count


if __name__=="__main__":
    print(f"Queued {run()} outlet sales deadline notification(s).")
