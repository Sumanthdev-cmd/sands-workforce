HOOK='''
# financial-person-names-v1
from app.services import financial_person_names as _financial_names
import sys as _financial_names_sys
_names_previous_listing = listing
_names_previous_export = export_data

def resolve(db,org,key,value):
    return _financial_names.resolve(_financial_names_sys.modules[__name__],db,org,key,value)

def fields(db,org,row):
    return _financial_names.fields(_financial_names_sys.modules[__name__],db,org,row)

def listing(db,org,kind,start=None,end=None,offset=0):
    result=_names_previous_listing(db,org,kind,start,end,offset)
    if kind in ('employee-settlement','vendor-settlement'):
        result=dict(result);result['items']=[dict(item) for item in result['items']]
        for item in result['items']:
            from uuid import UUID as _NameUUID
            identity=resolve(db,org,kind.split('-')[0]+'_id',_NameUUID(item['id']))
            item['reference']=(identity or 'Name unavailable')+' ['+item['id']+']'
    return result

def export_data(db,user,kind,record_id):
    data=_names_previous_export(db,user,kind,record_id)
    data=dict(data)
    exporter=resolve(db,user.organization_id,'actor_id',user.id)
    if exporter:data['exported_by']=exporter
    return data
'''
def integrate(s):
    if '# financial-person-names-v1' in s:
        if s.endswith(HOOK):return s
        raise RuntimeError('Existing person-name update differs. No files changed.')
    for anchor in ('def resolve(', 'def fields(', 'def listing(', 'def export_data('):
        if anchor not in s:raise RuntimeError('Financial Records service differs. No files changed.')
    return s.rstrip()+'\n'+HOOK
