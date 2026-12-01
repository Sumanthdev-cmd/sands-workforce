import sys,types,sqlite3,json,unittest
from pathlib import Path
# SQLite integration exercises the actual queries using a small SQLAlchemy-shaped adapter.
sys.modules.setdefault('sqlalchemy',types.SimpleNamespace(text=lambda s:s))
import financial_salary_holds as h
from fastapi import HTTPException
class Rows:
 def __init__(self,c):self.rows=[dict(r) for r in c.fetchall()]
 def mappings(self):return self
 def __iter__(self):return iter(self.rows)
 def first(self):return self.rows[0] if self.rows else None
class DB:
 def __init__(self):self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
 def execute(self,s,p=None):return Rows(self.c.execute(str(s),p or {}))
class Service:
 def table(self,db,name):
  rows=db.c.execute('PRAGMA table_info('+name+')').fetchall()
  return types.SimpleNamespace(c={r['name']:True for r in rows}) if rows else None
 def resolve(self,db,org,key,pid):return str(pid)
 def formatted(self,x):return str(x) if x is not None else 'Not recorded'
class HoldsTest(unittest.TestCase):
 def setUp(self):
  self.db=DB();self.s=Service();c=self.db.c
  c.executescript('''CREATE TABLE salary_holds(id TEXT,organization_id TEXT,employee_id TEXT,hold_from TEXT,hold_to TEXT,reason TEXT,is_active INTEGER);
CREATE TABLE payroll_runs(id TEXT,organization_id TEXT,period_start TEXT,period_end TEXT,status TEXT);
CREATE TABLE payroll_items(id TEXT,organization_id TEXT,employee_id TEXT,payroll_run_id TEXT,calculation_details TEXT,net_salary REAL,is_held INTEGER,hold_reason TEXT);
CREATE TABLE vendor_payroll_items(id TEXT,organization_id TEXT,vendor_id TEXT,payroll_run_id TEXT,calculation_details TEXT,net_salary REAL);
CREATE TABLE payroll_hold_releases(organization_id TEXT,kind TEXT,source_item_id TEXT,reason TEXT,created_at TEXT);
INSERT INTO payroll_runs VALUES('run','SBG','2026-10-01','2026-10-31','FINALIZED');
INSERT INTO payroll_runs VALUES('other','OTHER','2026-10-01','2026-10-31','FINALIZED');
INSERT INTO salary_holds VALUES('policy','SBG','EMP001','2026-09-15','2026-11-15','MD hold',1);''')
  snapshot=json.dumps({'payroll_controls':{'held':True,'held_amount':18500,'hold_reason':'Period hold','currency':'INR'}})
  c.execute('INSERT INTO vendor_payroll_items VALUES(?,?,?,?,?,?)',('ven','SBG','VEN012','run',snapshot,0))
  c.execute('INSERT INTO vendor_payroll_items VALUES(?,?,?,?,?,?)',('secret','OTHER','OTHER_VENDOR','other',snapshot,0))
  c.execute('INSERT INTO payroll_items VALUES(?,?,?,?,?,?,?,?)',('emp','SBG','EMP002','run',snapshot,0,1,'Employee hold'))
 def test_both_kinds_and_policy_overlap(self):
  r=h.listing(self.s,self.db,'SBG','2026-10-01','2026-10-31');self.assertEqual({x['id'] for x in r['items']},{'ven','emp','policy'});self.assertEqual(next(x['amount'] for x in r['items'] if x['id']=='ven'),18500)
 def test_dates_exclude_other_months(self):self.assertEqual(h.listing(self.s,self.db,'SBG','2026-12-01','2026-12-31')['items'],[])
 def test_release_not_paid(self):
  self.db.c.execute("INSERT INTO payroll_hold_releases VALUES('SBG','vendor','ven','Release approved','2026-11-05')")
  self.assertEqual(h.get_record(self.s,self.db,'SBG','ven')['status'],'RELEASED FOR ARREARS')
 def test_cross_tenant_detail_denied(self):
  with self.assertRaises(HTTPException) as e:h.get_record(self.s,self.db,'SBG','secret')
  self.assertEqual(e.exception.status_code,404)
 def test_export_snapshot(self):
  u=types.SimpleNamespace(organization_id='SBG',organization=types.SimpleNamespace(name='SBG',code='SBG'),employee_code='ADMIN001')
  r=h.export(self.s,self.db,u,'ven');self.assertIn(('Held amount','18500'),r['sections'][0][1]);self.assertEqual(r['status'],'HELD')
 def test_pagination_stable(self):
  snapshot=json.dumps({'payroll_controls':{'held':True,'held_amount':10}})
  for i in range(65):self.db.c.execute('INSERT INTO vendor_payroll_items VALUES(?,?,?,?,?,?)',(f'v{i:03}','SBG','VEN','run',snapshot,0))
  a=h.listing(self.s,self.db,'SBG',offset=0);b=h.listing(self.s,self.db,'SBG',offset=50)
  self.assertTrue(a['has_more']);self.assertFalse(b['has_more']);self.assertFalse({x['id'] for x in a['items']}&{x['id'] for x in b['items']});self.assertEqual(len(a['items'])+len(b['items']),68)
 def test_unheld_excluded(self):
  self.db.c.execute("UPDATE vendor_payroll_items SET calculation_details='{}' WHERE id='ven'")
  self.assertNotIn('ven',[x['id'] for x in h.listing(self.s,self.db,'SBG')['items']])
 def test_bad_range(self):
  with self.assertRaises(HTTPException):h.listing(self.s,self.db,'SBG','2026-11-01','2026-10-01')
 def test_no_writes(self):
  self.db.c.execute('PRAGMA query_only=ON');h.listing(self.s,self.db,'SBG');h.get_record(self.s,self.db,'SBG','ven')
if __name__=='__main__':unittest.main()
