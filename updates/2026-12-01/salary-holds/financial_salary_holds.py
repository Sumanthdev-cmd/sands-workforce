"""Read-only projection of policy holds and employee/vendor payroll hold snapshots."""
import json
from datetime import date,datetime,timezone
from decimal import Decimal
from sqlalchemy import text
from fastapi import HTTPException


def details(value):
    if isinstance(value,dict):return value
    if isinstance(value,str):
        try:return json.loads(value)
        except (ValueError,TypeError):pass
    return {}


def payroll_record(row,kind,release=None):
    c=details(row.get('calculation_details')).get('payroll_controls') or {}
    amount=c.get('held_amount')
    if amount is None:amount=details(row.get('calculation_details')).get('net_before_hold')
    if amount is None:amount=row.get('net_salary')
    status='RELEASED FOR ARREARS' if release else 'HELD'
    return dict(id=row['id'],source=kind+' payroll',person_key=kind+'_id',person_id=row[kind+'_id'],
        date=row['period_end'],period_start=row['period_start'],period_end=row['period_end'],
        status=status,payroll_status=row['payroll_status'],amount=amount,currency=c.get('currency') or 'INR',
        reason=c.get('hold_reason') or row.get('hold_reason') or 'No reason saved in this payroll snapshot.',
        run_id=row['payroll_run_id'],release_reason=(release or {}).get('reason'),
        released_at=(release or {}).get('created_at'),policy=False)


def policy_record(row):
    return dict(id=row['id'],source='Salary hold register',person_key='employee_id',person_id=row['employee_id'],
        date=row['hold_from'],period_start=row['hold_from'],period_end=row.get('hold_to'),
        status='ACTIVE HOLD' if row.get('is_active') else 'RELEASED',amount=None,currency='INR',
        reason=row.get('reason') or '',policy=True)


def records(service,db,org,start=None,end=None,offset=0,record_id=None):
    """Take at most offset+51 per source; merge once for stable global pagination."""
    if start and end and start>end:raise HTTPException(422,'From date must be on or before To date.')
    params=dict(org=org,limit=offset+51)
    if start:params['start']=start
    if end:params['end']=end
    if record_id:params['rid']=record_id
    result=[]
    policy=service.table(db,'salary_holds')
    if policy is not None:
        cond='organization_id=:org'
        if start:cond+=' AND (hold_to IS NULL OR hold_to>=:start)'
        if end:cond+=' AND hold_from<=:end'
        if record_id:cond+=' AND id=:rid'
        rows=db.execute(text('SELECT * FROM salary_holds WHERE '+cond+' ORDER BY hold_from DESC,id LIMIT :limit'),params).mappings()
        result.extend(policy_record(dict(r)) for r in rows)
    runs=service.table(db,'payroll_runs')
    releases=service.table(db,'payroll_hold_releases')
    if runs is not None:
        for kind,name in [('employee','payroll_items'),('vendor','vendor_payroll_items')]:
            t=service.table(db,name)
            if t is None or 'calculation_details' not in t.c:continue
            flag="CAST(COALESCE(i.calculation_details -> 'payroll_controls' ->> 'held','false') AS VARCHAR) IN ('true','1')"
            if 'is_held' in t.c:flag='('+flag+' OR i.is_held=true)'
            cond='i.organization_id=:org AND r.organization_id=:org AND '+flag
            if start:cond+=' AND r.period_end>=:start'
            if end:cond+=' AND r.period_start<=:end'
            if record_id:cond+=' AND i.id=:rid'
            rows=db.execute(text(f'SELECT i.*,r.period_start,r.period_end,r.status AS payroll_status FROM {name} i JOIN payroll_runs r ON r.id=i.payroll_run_id WHERE '+cond+' ORDER BY r.period_end DESC,i.id LIMIT :limit'),params).mappings()
            for raw in rows:
                row=dict(raw);release=None
                if releases is not None:
                    release=db.execute(text('SELECT * FROM payroll_hold_releases WHERE organization_id=:org AND kind=:kind AND source_item_id=:source'),dict(org=org,kind=kind,source=row['id'])).mappings().first()
                result.append(payroll_record(row,kind,dict(release) if release else None))
    # Source tie-breaker is stable even where dates are equal.
    result.sort(key=lambda r:(str(r['id']),r['source']))
    result.sort(key=lambda r:str(r['date'] or ''),reverse=True)
    return result


def get_record(service,db,org,rid):
    matches=records(service,db,org,record_id=rid)
    if not matches:raise HTTPException(404,'Salary hold not found in your organisation.')
    if len(matches)>1:raise HTTPException(409,'Salary hold identifier is ambiguous; contact support.')
    return matches[0]


def listing(service,db,org,start=None,end=None,offset=0):
    rows=records(service,db,org,start,end,offset)
    output=[]
    for r in rows[offset:offset+50]:
        person=service.resolve(db,org,r['person_key'],r['person_id']) or 'Person unavailable'
        period=f"{r['period_start']} to {r['period_end'] or 'open-ended'}"
        state=r['status']+((' · '+r['payroll_status']) if r.get('payroll_status') else '')
        output.append(dict(id=str(r['id']),date=str(r['date'])[:10],reference=f"{person} · {r['source']} · {period} · {r['reason']}",status=state,amount=r['amount'],currency=r['currency']))
    return dict(items=output,has_more=len(rows)>offset+50,date_field='hold interval / payroll period overlaps selection')


def export(service,db,user,rid):
    r=get_record(service,db,user.organization_id,rid)
    person=service.resolve(db,user.organization_id,r['person_key'],r['person_id']) or str(r['person_id'])
    values=[('Person',person),('Source',r['source']),('From',r['period_start']),('To',r['period_end']),('Hold status',r['status']),('Reason',r['reason'])]
    for label,key in [('Payroll run','run_id'),('Payroll status','payroll_status'),('Held amount','amount'),('Released for arrears at','released_at'),('Release reason','release_reason')]:
        if r.get(key) is not None:values.append((label,r[key]))
    values.append(('Payment note','Release for arrears is not confirmation of payment. Policy register and payroll snapshots may describe the same hold; do not add them together.'))
    return dict(title='Salary hold record',organization=user.organization.name,code=user.organization.code,id=str(rid),status=r['status'],currency=r['currency'],generated_at=datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M:%S UTC'),exported_by=user.employee_code,sections=[('Saved hold details',[(k,service.formatted(v)) for k,v in values])])
