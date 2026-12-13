"""Run every five minutes from a dedicated systemd timer."""
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from sqlalchemy import text
from app.db.session import SessionLocal
from app.services.notification_service import queue_user_notification

def stages(hearing_date,local_today):
 days=(hearing_date-local_today).days
 if days==0:return ['TODAY']
 if 1<=days<=7:return ['WEEK']
 return []
def run(now=None):
 now=now or datetime.now(timezone.utc);count=0
 with SessionLocal() as db:
  if not db.scalar(text('SELECT pg_try_advisory_xact_lock(717410322)')):return 0
  # Lock cases then hearings, matching editing lock order.
  cases=list(db.execute(text("SELECT id,organization_id,code,title FROM legal_cases WHERE status!='CLOSED' ORDER BY id FOR UPDATE" )).mappings())
  for case in cases:
   org=case['organization_id']
   recipients=list(db.execute(text("""SELECT DISTINCT u.id FROM users u JOIN user_roles ur ON ur.user_id=u.id
    JOIN roles r ON r.id=ur.role_id WHERE u.organization_id=:org AND u.is_active=true AND r.code IN ('ADMIN','MD')"""),{'org':org}).scalars())
   rows=db.execute(text("SELECT * FROM legal_hearings WHERE case_id=:id AND organization_id=:org AND status='SCHEDULED' ORDER BY id FOR UPDATE"),{'id':case['id'],'org':org}).mappings()
   for hearing in rows:
    local=now.astimezone(ZoneInfo(hearing['timezone']))
    for stage in stages(hearing['hearing_date'],local.date()):
     for recipient in recipients:
      params={'hid':hearing['id'],'version':hearing['reminder_version'],'user':recipient,'stage':stage}
      inserted=db.execute(text('''INSERT INTO legal_hearing_reminders(hearing_id,hearing_version,recipient_id,stage)
       VALUES (:hid,:version,:user,:stage) ON CONFLICT DO NOTHING RETURNING hearing_id'''),params).scalar()
      if not inserted:continue
      label='Court hearing today' if stage=='TODAY' else 'Upcoming court hearing'
      body=f"{case['code']} — {case['title']}\n{hearing['hearing_date'].strftime('%d/%m/%Y')} at {hearing['hearing_time'].strftime('%H:%M')} ({hearing['timezone']})\nVenue: {hearing['venue'] or 'See case details'}"
      queue_user_notification(db,organization_id=org,recipient_user_id=recipient,title=label,body=body,
       dedupe_key=f"legal:{hearing['id']}:{hearing['reminder_version']}:{recipient}:{stage}",route=f"/module/legal-cases?case={case['id']}",module='legal-cases',event='COURT_HEARING_REMINDER',entity_id=hearing['id'])
      count+=1
  db.commit()
 return count
if __name__=='__main__':print(f'Queued {run()} hearing reminder(s).')
