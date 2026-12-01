import sys,types,sqlite3,json,unittest
sys.modules.setdefault('sqlalchemy',types.SimpleNamespace(text=lambda x:x))
import payroll_month_analysis as a
class R:
 def __init__(self,c):self.rows=[dict(r) for r in c.fetchall()]
 def mappings(self):return self
 def first(self):return self.rows[0] if self.rows else None
 def __iter__(self):return iter(self.rows)
class DB:
 def __init__(self):self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
 def execute(self,q,p):return R(self.c.execute(q,{k:str(v) if hasattr(v,'isoformat') else v for k,v in p.items()}))
class S:
 def table(self,db,name):return True if db.c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() else None
 def resolve(self,db,org,key,value):return 'Name ('+value+')'
class AnalysisTest(unittest.TestCase):
 def setUp(self):
  self.db=DB();self.s=S();self.user=types.SimpleNamespace(organization_id='SBG')
  self.db.c.executescript('''CREATE TABLE payroll_runs(id TEXT,organization_id TEXT,period_start TEXT,period_end TEXT,status TEXT,total_net REAL);
CREATE TABLE payroll_items(id TEXT,organization_id TEXT,employee_id TEXT,payroll_run_id TEXT,calculation_details TEXT,gross_earned REAL,net_salary REAL,basic_earned REAL,fixed_deduction REAL,other_deductions REAL,salary_advance_deduction REAL,payable_days REAL,is_held INTEGER);
CREATE TABLE vendor_payroll_items(id TEXT,organization_id TEXT,vendor_id TEXT,payroll_run_id TEXT,calculation_details TEXT,gross_earned REAL,net_salary REAL,basic_earned REAL,fixed_deduction REAL,other_deductions REAL,salary_advance_deduction REAL,payable_days REAL);
INSERT INTO payroll_runs VALUES('sep','SBG','2026-09-01','2026-09-30','FINALIZED',803341.68),('oct','SBG','2026-10-01','2026-10-31','CALCULATED',774531.51);''')
  for run,net in [('sep',803341.68),('oct',774531.51)]:self.row('employee',run+'-e','EMP001',run,net,net)
 def row(self,kind,rid,pid,run,gross,net,currency='INR',held=0):
  d=json.dumps({'payroll_controls':{'currency':currency,'held':bool(held),'held_amount':held,'hold_reason':'Manual hold' if held else ''}})
  if kind=='employee':self.db.c.execute('INSERT INTO payroll_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(rid,'SBG',pid,run,d,gross,net,gross,0,0,0,30,bool(held)))
  else:self.db.c.execute('INSERT INTO vendor_payroll_items VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(rid,'SBG',pid,run,d,gross,net,gross,0,0,0,30))
 def result(self):return a.comparison(self.s,self.db,self.user,'oct')
 def test_screenshot_change(self):
  text=str(self.result());self.assertIn('-28,810.17',text);self.assertIn('-3.59%',text);self.assertIn('Reconciled.',text)
 def test_hold_effect(self):
  self.row('vendor','vsep','VEN012','sep',18500,18500);self.row('vendor','voct','VEN012','oct',18500,0,held=18500)
  text=str(self.result());self.assertIn('Salary withheld',text);self.assertIn('effect on payable -18,500.00',text)
 def test_no_previous(self):self.db.c.execute("DELETE FROM payroll_runs WHERE id='sep'");self.assertIn('No finalized payroll',str(self.result()))
 def test_ambiguous_previous(self):self.db.c.execute("INSERT INTO payroll_runs SELECT 'sep2',organization_id,period_start,period_end,status,total_net FROM payroll_runs WHERE id='sep'");self.assertIn('Multiple finalized',str(self.result()))
 def test_wrong_tenant(self):self.user.organization_id='OTHER';self.assertIn('not found in this organisation',str(self.result()))
 def test_partial_period(self):self.db.c.execute("UPDATE payroll_runs SET period_start='2026-10-05' WHERE id='oct'");self.assertIn('partial or non-monthly',str(self.result()))
 def test_currency_separation(self):self.row('vendor','usd','V1','oct',50,50,currency='USD');self.assertIn('Currencies are kept separate',str(self.result()));self.assertIn('Payable summary · USD',str(self.result()))
 def test_new_and_missing(self):self.row('vendor','new','V1','oct',50,50);self.row('vendor','old','V2','sep',100,100);s=str(self.result());self.assertIn('Added to current payroll',s);self.assertIn('Not in current payroll',s)
 def test_zero_baseline(self):self.db.c.execute("UPDATE payroll_items SET net_salary=0,gross_earned=0,basic_earned=0 WHERE payroll_run_id='sep'");self.assertIn('previous amount is zero',str(self.result()))
 def test_readonly(self):self.db.c.execute('PRAGMA query_only=ON');self.result()
 def test_reconciliation_warning(self):self.db.c.execute("UPDATE payroll_runs SET total_net=1 WHERE id='oct'");self.assertIn('reconciliation warning',str(self.result()))
 def test_duplicate_person(self):self.row('employee','duplicate','EMP001','oct',10,10);self.assertIn('Duplicate person',str(self.result()))
if __name__=='__main__':unittest.main()
