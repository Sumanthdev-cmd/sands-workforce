"""Explain changes between saved monthly payrolls without changing either payroll."""
import calendar,json
from collections import defaultdict
from datetime import date,timedelta
from decimal import Decimal,ROUND_HALF_UP
from sqlalchemy import text

ZERO=Decimal('0');PENNY=Decimal('.01')
def money(v):
    try:
        x=Decimal(str(v or 0));return x if x.is_finite() else ZERO
    except Exception:return ZERO

def fmt(v):return f'{money(v).quantize(PENNY,rounding=ROUND_HALF_UP):,.2f}'
def obj(v):
    if isinstance(v,dict):return v
    try:return json.loads(v or '{}')
    except (ValueError,TypeError):return {}
def day(v):return v if isinstance(v,date) else date.fromisoformat(str(v)[:10])

def totals(row,currency):
    d=obj(row.get('calculation_details'));c=d.get('payroll_controls') or {}
    held=bool(c.get('held') or row.get('is_held'))
    parts={k:money(row.get(k)) for k in ('basic_earned','hra_earned','conveyance_earned','other_allowance_earned','daily_allowance_earned','fixed_deduction','other_deductions','salary_advance_deduction')}
    parts['overtime']=money(d.get('overtime_benefit',row.get('overtime_benefit')))
    parts['arrears']=money(c.get('arrears_total'))
    gross=money(row.get('gross_earned'));net=money(row.get('net_salary'))
    earned=sum(parts[k] for k in ('basic_earned','hra_earned','conveyance_earned','other_allowance_earned','daily_allowance_earned','overtime','arrears'))
    parts['other_gross']=gross-earned
    deductions=sum(parts[k] for k in ('fixed_deduction','other_deductions','salary_advance_deduction'))
    parts['held']=money(c['held_amount']) if held and c.get('held_amount') is not None else (money(d.get('net_before_hold',gross-deductions)) if held else ZERO)
    parts['reconciliation']=net-(gross-deductions-parts['held'])
    parts.update(gross=gross,net=net)
    return dict(parts=parts,currency=c.get('currency') or currency or 'UNKNOWN',held=held,days=row.get('payable_days'),structure=str(row.get('salary_structure_id') or row.get('vendor_salary_structure_id') or ''),reason=c.get('hold_reason') or row.get('hold_reason'))

LABELS={'basic_earned':'Basic earned','hra_earned':'HRA earned','conveyance_earned':'Conveyance earned','other_allowance_earned':'Other allowance earned','daily_allowance_earned':'Daily allowance','overtime':'Overtime','arrears':'Arrears','other_gross':'Other/unclassified gross','fixed_deduction':'Fixed deductions','other_deductions':'Other deductions (including saved late/manual deductions)','salary_advance_deduction':'Advance recovery','held':'Salary withheld','reconciliation':'Unexplained saved-item adjustment'}
NEGATIVE={'fixed_deduction','other_deductions','salary_advance_deduction','held'}

def items(service,db,org,run):
    result={}
    for kind,name,st in [('employee','payroll_items','salary_structures'),('vendor','vendor_payroll_items','vendor_salary_structures')]:
        if service.table(db,name) is None:continue
        rows=db.execute(text(f'SELECT * FROM {name} WHERE organization_id=:org AND payroll_run_id=:run'),dict(org=org,run=run)).mappings()
        for raw in rows:
            r=dict(raw);key=(kind,str(r[kind+'_id']))
            if key in result:raise ValueError('Duplicate person in payroll; comparison cannot safely group this run.')
            currency=None;sid=r.get('salary_structure_id') or r.get('vendor_salary_structure_id')
            if sid and service.table(db,st) is not None:
                v=db.execute(text(f'SELECT currency FROM {st} WHERE organization_id=:org AND id=:id'),dict(org=org,id=sid)).mappings().first()
                currency=v['currency'] if v else None
            result[key]=dict(row=r,**totals(r,currency))
    return result

def comparison(service,db,user,rid):
    org=user.organization_id
    run=db.execute(text('SELECT * FROM payroll_runs WHERE organization_id=:org AND id=:id'),dict(org=org,id=rid)).mappings().first()
    if not run:return [('Payroll month comparison',[('Comparison unavailable','Selected payroll was not found in this organisation.')])]
    start,end=day(run['period_start']),day(run['period_end'])
    header=[('Selected payroll',f'{start:%d/%m/%Y} to {end:%d/%m/%Y} · {run["status"]}'),('Basis','Saved payroll amounts, not a future prediction or proof of payment.')]
    if start.day!=1 or end!=date(start.year,start.month,calendar.monthrange(start.year,start.month)[1]):
        return [('Payroll month comparison',header+[('Comparison unavailable','This is a partial or non-monthly period. A full-month baseline would not be like-for-like.')])]
    prev_end=start-timedelta(days=1);prev_start=prev_end.replace(day=1)
    previous=list(db.execute(text("SELECT * FROM payroll_runs WHERE organization_id=:org AND period_start=:start AND period_end=:end AND status='FINALIZED' ORDER BY id"),dict(org=org,start=prev_start,end=prev_end)).mappings())
    if len(previous)!=1:
        reason='No finalized payroll exists for the previous calendar month.' if not previous else 'Multiple finalized payrolls exist for the previous month; choose/reconcile the baseline before comparison.'
        return [('Payroll month comparison',header+[('Comparison unavailable',reason)])]
    previous=previous[0];header.append(('Previous payroll',f'{prev_start:%d/%m/%Y} to {prev_end:%d/%m/%Y} · FINALIZED'))
    try:current=items(service,db,org,rid);old=items(service,db,org,previous['id'])
    except ValueError as e:return [('Payroll month comparison',header+[('Comparison unavailable',str(e))])]
    if not current or not old:return [('Payroll month comparison',header+[('Comparison unavailable','One payroll has no saved item rows. Missing rows are not assumed to be zero payroll.')])]
    groups=defaultdict(lambda:[defaultdict(lambda:ZERO),defaultdict(lambda:ZERO)])
    for index,collection in enumerate((old,current)):
        for (kind,pid),r in collection.items():
            for k,v in r['parts'].items():groups[r['currency']][index][k]+=v
    sections=[('Payroll month comparison',header)]
    single=len(groups)==1 and 'UNKNOWN' not in groups
    for currency,(before,after) in sorted(groups.items()):
        diff=after['net']-before['net'];percent='Not applicable (previous amount is zero)' if before['net']==0 else f'{diff/before["net"]*100:+.2f}%'
        summary=[('Currency',currency+(' · currency missing in saved source; verify before interpreting totals' if currency=='UNKNOWN' else '')),('Previous payable',fmt(before['net'])),('Current payable',fmt(after['net'])),('Change',f'{fmt(diff)} ({percent})')]
        for kind in ('employee','vendor'):
            a=sum((r['parts']['net'] for (k,p),r in old.items() if k==kind and r['currency']==currency),ZERO)
            b=sum((r['parts']['net'] for (k,p),r in current.items() if k==kind and r['currency']==currency),ZERO)
            summary.append((kind.title()+' payable',f'{fmt(a)} → {fmt(b)}; change {fmt(b-a)}'))
        summary.append(('People included',f"Previous {sum(r['currency']==currency for r in old.values())}; current {sum(r['currency']==currency for r in current.values())}. Added/missing rows are payroll membership changes, not proof of joining/leaving."))
        if single:
            for title,snapshot,calculated in [('Previous',previous,before['net']),('Current',run,after['net'])]:
                mismatch=money(snapshot.get('total_net'))-calculated
                if abs(mismatch)>PENNY:summary.append((title+' reconciliation warning',f'Saved run total {fmt(snapshot.get("total_net"))} differs from item sum {fmt(calculated)} by {fmt(mismatch)}. Review before relying on the comparison.'))
        else:summary.append(('Run totals','Currencies are kept separate; a combined run total is not used for currency reconciliation.'))
        sections.append(('Payable summary · '+currency,summary))
        bridge=[];effect=ZERO
        for k,label in LABELS.items():
            delta=after[k]-before[k];impact=-delta if k in NEGATIVE else delta;effect+=impact
            if delta or before[k] or after[k]:bridge.append((label,f'{fmt(before[k])} → {fmt(after[k])}; effect on payable {fmt(impact)}'))
        bridge.append(('Bridge check',f'Component effects {fmt(effect)}; payable change {fmt(diff)}. '+('Reconciled.' if abs(effect-diff)<=PENNY else 'Not reconciled; review required.')))
        bridge.append(('Interpretation','Positive effects increase payable; negative effects decrease it. Earned amounts already reflect saved proration/absence, so absence is not deducted again. Changes identify accounting drivers; rate or attendance causes need the underlying records.'))
        sections.append(('Why payable changed · '+currency,bridge))
    changes=[]
    for key in set(current)|set(old):
        a=old.get(key);b=current.get(key);kind,pid=key
        an=a['parts']['net'] if a else ZERO;bn=b['parts']['net'] if b else ZERO
        if a and b and a['currency']==b['currency'] and a['parts']==b['parts'] and a['days']==b['days']:continue
        identity=service.resolve(db,org,kind+'_id',(b or a)['row'][kind+'_id']) or (kind.title()+' '+pid)
        notes=[]
        if not a:notes.append('Added to current payroll')
        elif not b:notes.append('Not in current payroll')
        if a and b:
            if a['days']!=b['days']:notes.append(f'Payable days {a["days"]} → {b["days"]}')
            if a['structure']!=b['structure']:notes.append('Salary structure reference changed')
            if a['currency']==b['currency']:
                for k,label in LABELS.items():
                    d=b['parts'][k]-a['parts'][k]
                    if d:notes.append(label+' '+fmt(d))
            else:notes.append('Currency changed; amounts must not be subtracted across currencies')
        if (b or a).get('reason'):notes.append('Hold reason: '+str((b or a)['reason']))
        currencies=f'{a["currency"] if a else (b or a)["currency"]} {fmt(an)} → {b["currency"] if b else a["currency"]} {fmt(bn)}'
        delta=f'; net change {fmt(bn-an)}' if not (a and b and a['currency']!=b['currency']) else ''
        changes.append((abs(bn-an) if delta else ZERO,identity+' ['+pid+']',currencies+delta+'. '+'; '.join(notes)))
    changes.sort(key=lambda x:(-x[0],x[1]))
    sections.append(('Person-by-person changes',[(name,value) for _,name,value in changes] or [('No changes','Saved item amounts and payable days match the previous month.')]))
    return sections
