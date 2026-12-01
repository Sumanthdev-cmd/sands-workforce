import sys,types,sqlite3,unittest
sys.modules.setdefault('sqlalchemy',types.SimpleNamespace(text=lambda s:s))
import financial_person_names as n
class Result:
 def __init__(self,c):self.rows=[dict(x) for x in c.fetchall()]
 def mappings(self):return self
 def first(self):return self.rows[0] if self.rows else None
class DB:
 def __init__(self):self.c=sqlite3.connect(':memory:');self.c.row_factory=sqlite3.Row
 def execute(self,q,p):return Result(self.c.execute(q,p))
class Service:
 EXCLUDE={'organization_id'}
 def table(self,db,name):
  cols=db.c.execute('PRAGMA table_info('+name+')').fetchall()
  return types.SimpleNamespace(c={x['name']:True for x in cols}) if cols else None
 def formatted(self,v):return str(v)
class NamesTest(unittest.TestCase):
 def setUp(self):
  self.s=Service();self.db=DB();self.db.c.executescript('''CREATE TABLE employees(id TEXT,organization_id TEXT,user_id TEXT,first_name TEXT,last_name TEXT,is_archived INTEGER);CREATE TABLE users(id TEXT,organization_id TEXT,employee_code TEXT);CREATE TABLE vendors(id TEXT,organization_id TEXT,code TEXT,name TEXT);
INSERT INTO employees VALUES('e1','SBG','u1','Kantharaju','N K Advocate',1);
INSERT INTO employees VALUES('e2','SBG','u2','Admin','Person',0);
INSERT INTO users VALUES('u1','SBG','EMP009'),('u2','SBG','ADMIN001');
INSERT INTO vendors VALUES('v1','SBG','VEN012','Yathish');''')
 def test_archived_employee(self):self.assertEqual(n.resolve(self.s,self.db,'SBG','employee_id','e1'),'Kantharaju N K Advocate (EMP009)')
 def test_actor_has_name(self):self.assertEqual(n.resolve(self.s,self.db,'SBG','settled_by','u2'),'Admin Person (ADMIN001)')
 def test_vendor(self):self.assertEqual(n.resolve(self.s,self.db,'SBG','vendor_id','v1'),'Yathish (VEN012)')
 def test_settlement_person_id(self):
  f=n.fields(self.s,self.db,'SBG',dict(kind='employee',person_id='e1'));self.assertIn(('Person / ID','Kantharaju N K Advocate (EMP009) [e1]'),f)
 def test_tenant_isolation(self):self.assertIsNone(n.resolve(self.s,self.db,'OTHER','employee_id','e1'));self.assertIsNone(n.resolve(self.s,self.db,'OTHER','actor_id','u2'))
 def test_missing_name(self):
  self.db.c.execute("INSERT INTO users VALUES('u3','SBG','EMP003')");self.assertEqual(n.resolve(self.s,self.db,'SBG','actor_id','u3'),'Name unavailable (EMP003)')
 def test_unknown_id_preserved(self):self.assertIn(('Person / ID','missing'),n.fields(self.s,self.db,'SBG',dict(kind='employee',person_id='missing')))
 def test_vendor_settlement(self):self.assertIn(('Person / ID','Yathish (VEN012) [v1]'),n.fields(self.s,self.db,'SBG',dict(kind='vendor',person_id='v1')))
 def test_read_only(self):self.db.c.execute('PRAGMA query_only=ON');n.resolve(self.s,self.db,'SBG','employee_id','e1')
if __name__=='__main__':unittest.main()
