"""Tenant-scoped identity labels; deliberately includes retained archived profiles."""
from sqlalchemy import text

NAME_FIELDS=('full_name','first_name','last_name','name','employee_code','code','user_id')
def get_person(service,db,org,target,key,value):
    t=service.table(db,target)
    if t is None or key not in t.c:return None
    names=[x for x in NAME_FIELDS if x in t.c]
    if not names:return None
    row=db.execute(text('SELECT '+','.join(names)+' FROM '+target+' WHERE organization_id=:org AND '+key+'=:value'),dict(org=org,value=value)).mappings().first()
    return dict(row) if row else None

def person_name(row):
    if not row:return ''
    return (row.get('full_name') or row.get('name') or ' '.join(str(row.get(x) or '').strip() for x in ('first_name','last_name')).strip()).strip()

def resolve(service,db,org,key,value):
    if value is None:return None
    target='users' if key.endswith('_user_id') or key in {'md_user_id','settled_by','archived_by','actor_id'} else 'employees' if key=='employee_id' else 'vendors' if key=='vendor_id' else None
    if not target:return None
    row=get_person(service,db,org,target,'id',value)
    if not row:return None
    name=person_name(row);code=row.get('employee_code') or row.get('code')
    if target=='employees' and row.get('user_id'):
        user=get_person(service,db,org,'users','id',row['user_id'])
        code=(user or {}).get('employee_code') or code
    elif target=='users':
        profile=get_person(service,db,org,'employees','user_id',value)
        name=person_name(profile) or name
    if name and code:return name+' ('+str(code)+')'
    if name:return name
    if code:return 'Name unavailable ('+str(code)+')'
    return 'Name unavailable'

def fields(service,db,org,row):
    output=[]
    for key,value in row.items():
        if key in service.EXCLUDE or value is None:continue
        lookup=key
        if key=='person_id' and row.get('kind') in ('employee','vendor'):lookup=row['kind']+'_id'
        label=key.replace('_',' ').capitalize()
        identity=resolve(service,db,org,lookup,value)
        if key=='person_id':label='Person / ID'
        output.append((label,identity+' ['+str(value)+']' if identity else service.formatted(value)))
    return output
