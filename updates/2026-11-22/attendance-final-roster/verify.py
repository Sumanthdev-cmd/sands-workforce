"""Read-only diagnostics. Never modifies source or business records."""
import os,sys,subprocess,json
from pathlib import Path

def worker():
 from sqlalchemy import text,select
 from app.db.session import SessionLocal
 from app.models import User,Organization
 import app.services.attendance_grid as service
 from datetime import date
 print('Loaded attendance source:',service.__file__)
 src=Path(service.__file__).read_text()
 print('Current roster filter:',"e.last_working_day<today" in src)
 print('Archive requires settlement:',"cs.settled_on IS NOT NULL AND cs.archived_at IS NOT NULL" in src)
 with SessionLocal() as db:
  db.execute(text('SET TRANSACTION READ ONLY'))
  rows=db.execute(text("""SELECT o.code AS organization,u.employee_code,u.is_active,e.employment_status,e.last_working_day,cs.archived_at,cs.settled_on
   FROM employees e JOIN users u ON u.id=e.user_id JOIN organizations o ON o.id=e.organization_id
   LEFT JOIN workforce_catalogue_state cs ON cs.organization_id=e.organization_id AND cs.person_id=e.id AND cs.kind='employee'
   WHERE u.employee_code IN ('ADMIN003','EMP009') ORDER BY o.code,u.employee_code""")).mappings().all()
  print('Selected employee records:')
  for r in rows:print(json.dumps(dict(r),default=str))
  org=db.scalar(select(Organization).where(Organization.code=='SBG'))
  if org:
   admin=db.scalar(select(User).where(User.organization_id==org.id,User.employee_code=='ADMIN001'))
   if admin:
    result=service.grid(db,admin,date(2026,10,23),date(2026,11,22))
    print('SBG grid row count:',len(result['rows']))
    print('Target codes returned by current source:',[r['code'] for r in result['rows'] if r.get('code') in ('ADMIN003','EMP009')])
    if any(r.get('code') in ('ADMIN003','EMP009') for r in result['rows']):raise RuntimeError('Former employees are still returned')
  db.rollback()
 print('CHECK COMPLETE. No business records or source files changed.')

if '--worker' in sys.argv:
 try:worker()
 except Exception as e:print('CHECK STOPPED:',type(e).__name__);sys.exit(1)
else:
 pid=subprocess.check_output(['systemctl','show','sands-backend','--property=MainPID','--value'],text=True).strip()
 if not pid.isdigit() or pid=='0':raise SystemExit('Backend process is not running.')
 proc=Path('/proc')/pid;cwd=Path(os.readlink(proc/'cwd'));cmd=(proc/'cmdline').read_bytes().split(b'\0');env={}
 for pair in (proc/'environ').read_bytes().split(b'\0'):
  if b'=' in pair:
   k,v=pair.split(b'=',1);env[k.decode()]=v.decode()
 candidates=[]
 for item in cmd:
  value=item.decode(errors='replace')
  if value.startswith('/'):
   p=Path(value)
   if p.name.startswith('python'):candidates.append(p)
   if p.name in ('uvicorn','gunicorn'):candidates.append(p.parent/'python')
 candidates.extend([cwd/'.venv/bin/python',cwd/'venv/bin/python'])
 interpreter=next((p for p in candidates if p.is_file()),None)
 if not interpreter:raise SystemExit('Could not locate running backend Python. Send this message.')
 print('Backend working directory:',cwd,flush=True)
 env['PYTHONPATH']=str(cwd)+os.pathsep+env.get('PYTHONPATH','')
 raise SystemExit(subprocess.run([str(interpreter),str(Path(__file__).resolve()),'--worker'],cwd=cwd,env=env).returncode)
