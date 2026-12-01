HOOK='''
# financial-payroll-holds-v1
from app.services import financial_salary_holds as _salary_hold_records
import sys as _financial_sys
_original_hold_listing = listing
_original_hold_record = record
_original_hold_export = export_data

def listing(db,org,kind,start=None,end=None,offset=0):
    if kind=='salary-holds':return _salary_hold_records.listing(_financial_sys.modules[__name__],db,org,start,end,offset)
    return _original_hold_listing(db,org,kind,start,end,offset)

def record(db,org,kind,record_id):
    if kind=='salary-holds':return _salary_hold_records.get_record(_financial_sys.modules[__name__],db,org,record_id)
    return _original_hold_record(db,org,kind,record_id)

def export_data(db,user,kind,record_id):
    if kind=='salary-holds':return _salary_hold_records.export(_financial_sys.modules[__name__],db,user,record_id)
    return _original_hold_export(db,user,kind,record_id)
'''
def integrate(s):
    if '# financial-payroll-holds-v1' in s:
        if s.endswith(HOOK):return s
        raise RuntimeError('Existing salary hold integration differs. No files changed.')
    for name in ['def listing(','def record(','def export_data(']:
        if s.count(name)!=1:raise RuntimeError('Unrecognised financial records service. No files changed.')
    return s.rstrip()+'\n'+HOOK
