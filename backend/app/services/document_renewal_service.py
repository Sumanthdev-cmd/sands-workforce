"""Renew expiry records with a new private file, retaining previous documents."""
from datetime import date,datetime,timedelta,timezone
from uuid import UUID,uuid4
from zoneinfo import ZoneInfo
from fastapi import HTTPException
from sqlalchemy import select,text
from app.models import DocumentRecord,Outlet,Vehicle,PropertyAsset
from app.services.asset_service import require_asset_manager,renewal_severity
from app.services.document_service import prepare_upload,ensure_document_access
from app.services.storage_service import get_s3_client
from app.schemas.documents import DocumentUploadRequest

SLOTS={
 'OUTLET':(Outlet,{'OUTLET_TRADE_LICENSE':'licence_expiry_date','OUTLET_EXCISE_LICENSE':'excise_expiry_date','OUTLET_RENT_AGREEMENT':'rent_agreement_expiry_date'}),
 'VEHICLE':(Vehicle,{'VEHICLE_INSURANCE':'insurance_expiry_date','VEHICLE_RC':'registration_expiry_date','VEHICLE_PUC':'pollution_expiry_date'}),
 'PROPERTY':(PropertyAsset,{'PROPERTY_TAX_RECEIPT':'next_tax_due_date'})}
def today(user):return datetime.now(timezone.utc).astimezone(ZoneInfo(user.organization.timezone or 'Asia/Kolkata')).date()
def get(db,model,id,org,lock=False):
 q=select(model).where(model.id==id,model.organization_id==org)
 if lock:q=q.with_for_update()
 r=db.scalar(q)
 if r is None:raise HTTPException(404,'Renewal record not found in your organisation.')
 return r
def target(db,user,kind,id,category,lock=False):
 if kind=='DOCUMENT':
  d=get(db,DocumentRecord,id,user.organization_id,lock);ensure_document_access(db,user=user,document=d)
  if d.status in ('ARCHIVED','UPLOAD_PENDING','SUPERSEDED'):raise HTTPException(409,'This document is archived or not uploaded. Refresh the renewal list.')
  if d.category!=category:raise HTTPException(409,'Document category changed. Refresh the list.')
  return d,d.owner_type,d.owner_id,d.category,d.expiry_date,d.title
 if kind not in SLOTS or category not in SLOTS[kind][1]:raise HTTPException(422,'Unsupported renewal type.')
 obj=get(db,SLOTS[kind][0],id,user.organization_id,lock)
 label=getattr(obj,'registration_number',None) or getattr(obj,'name',None) or str(id)
 return obj,kind,obj.id,category,getattr(obj,SLOTS[kind][1][category]),f'{label} — {category.replace("_"," ")}'
def due_items(db,user,days=90):
 require_asset_manager(db,user)
 end=today(user)+timedelta(days=days);items=[];covered=set()
 docs=list(db.scalars(select(DocumentRecord).where(DocumentRecord.organization_id==user.organization_id,DocumentRecord.expiry_date.is_not(None),DocumentRecord.status.notin_(['ARCHIVED','UPLOAD_PENDING','SUPERSEDED']))))
 for kind,(model,fields) in SLOTS.items():
  for obj in db.scalars(select(model).where(model.organization_id==user.organization_id,model.is_active.is_(True))):
   for cat,field in fields.items():
    due=getattr(obj,field)
    # Matching documents with equal dates belong to this exact asset slot.
    if due and due<=end:
     covered.update(d.id for d in docs if d.owner_type==kind and d.owner_id==obj.id and d.category==cat and d.expiry_date==due)
     label=getattr(obj,'registration_number',None) or getattr(obj,'name',None) or str(obj.id)
     items.append(dict(source_type=kind,source_id=obj.id,owner_type=kind,owner_id=obj.id,code=getattr(obj,'code',None) or label,title=label,renewal_type=cat,due_date=due))
 for d in docs:
  if d.id in covered or d.expiry_date>end:continue
  try:ensure_document_access(db,user=user,document=d)
  except HTTPException:continue
  label=d.title
  if d.owner_type in SLOTS and d.owner_id:
   try:
    obj=get(db,SLOTS[d.owner_type][0],d.owner_id,user.organization_id)
    label=(getattr(obj,'registration_number',None) or getattr(obj,'name',None) or '')+' — '+d.title
   except HTTPException:continue
  items.append(dict(source_type='DOCUMENT',source_id=d.id,owner_type=d.owner_type,owner_id=d.owner_id,code=d.category,title=label,renewal_type=d.category,due_date=d.expiry_date))
 for i in items:
  i['days_remaining']=(i['due_date']-today(user)).days;i['severity']=renewal_severity(i['days_remaining'])
 return sorted(items,key=lambda i:(i['due_date'],i['title'],str(i['source_id'])))
def validate_dates(old,new,user):
 if old is None:raise HTTPException(409,'No expiry date is recorded. Refresh the list.')
 if new<=old or new<=today(user):raise HTTPException(422,'New expiry must be after today and after the previous expiry.')
def start(db,user,p):
 require_asset_manager(db,user)
 obj,owner,owner_id,cat,old,title=target(db,user,p.source_type,p.source_id,p.category)
 if old!=p.expected_expiry_date:raise HTTPException(409,'Expiry date changed. Refresh and try again.')
 validate_dates(old,p.expiry_date,user)
 upload=DocumentUploadRequest(owner_type=owner,owner_id=owner_id,category=cat,title=title[:200],file_name=p.file_name,content_type=p.content_type,file_size=p.file_size,issue_date=p.issue_date,expiry_date=p.expiry_date,is_confidential=getattr(obj,'is_confidential',True),alert_days_before=getattr(obj,'alert_days_before',30),extra_data={'renewal_source_type':p.source_type,'renewal_source_id':str(p.source_id),'renewal_old_expiry':str(old)})
 result=prepare_upload(db,user=user,payload=upload)
 db.execute(text('''INSERT INTO document_renewal_requests(document_id,organization_id,source_type,source_id,category,old_expiry,new_expiry,created_by_user_id)
 VALUES (:doc,:org,:kind,:source,:category,:old,:new,:actor)'''),dict(doc=result['document_id'],org=user.organization_id,kind=p.source_type,source=p.source_id,category=cat,old=old,new=p.expiry_date,actor=user.id))
 db.commit();return result

def finish(db,user,id):
 require_asset_manager(db,user)
 # Serialise renewals in one organisation, including different uploads for the same expiry.
 db.execute(text('SELECT pg_advisory_xact_lock(hashtext(:org))'),{'org':str(user.organization_id)})
 r=db.execute(text('SELECT * FROM document_renewal_requests WHERE document_id=:id AND organization_id=:org FOR UPDATE'),{'id':id,'org':user.organization_id}).mappings().first()
 if not r:raise HTTPException(404,'Renewal upload not found.')
 if r['completed_at']:return {'message':'Renewal already saved.','document_id':id}
 # Lock the outlet before its document, as in direct outlet uploads.
 tracked_outlet=None
 if r['source_type']=='DOCUMENT' and r['category'] in ('OUTLET_BLUEPRINT','OUTLET_EXCISE_LICENSE'):
  prior=get(db,DocumentRecord,r['source_id'],user.organization_id)
  if prior.owner_type=='OUTLET' and prior.owner_id:
   tracked_outlet=get(db,Outlet,prior.owner_id,user.organization_id,True)
 obj,owner,owner_id,cat,old,title=target(db,user,r['source_type'],r['source_id'],r['category'],True)
 if old!=r['old_expiry']:raise HTTPException(409,'Another update changed this expiry. Your upload has not replaced the current document. Refresh and review.')
 validate_dates(old,r['new_expiry'],user)
 d=get(db,DocumentRecord,id,user.organization_id,True)
 if (d.owner_type,d.owner_id,d.category,d.expiry_date)!=(owner,owner_id,cat,r['new_expiry']) or d.status!='UPLOAD_PENDING':raise HTTPException(409,'Upload details changed. Start the renewal again.')
 try:head=get_s3_client().head_object(Bucket=d.s3_bucket,Key=d.s3_key)
 except Exception as exc:raise HTTPException(409,'The uploaded file could not be verified. Finish uploading and retry. If it persists, ask Admin to check storage access.') from exc
 if head.get('ContentLength')!=d.file_size:raise HTTPException(422,'Uploaded file size does not match. Upload the original file again.')
 previous=[]
 if r['source_type']=='DOCUMENT':previous=[obj]
 else:
  previous=list(db.scalars(select(DocumentRecord).where(DocumentRecord.organization_id==user.organization_id,DocumentRecord.owner_type==owner,DocumentRecord.owner_id==owner_id,DocumentRecord.category==cat,DocumentRecord.expiry_date==old,DocumentRecord.status.notin_(['ARCHIVED','UPLOAD_PENDING','SUPERSEDED']))))
  setattr(obj,SLOTS[owner][1][cat],r['new_expiry'])
 if r['source_type']=='DOCUMENT' and owner in SLOTS and cat in SLOTS[owner][1] and owner_id:
  asset=get(db,SLOTS[owner][0],owner_id,user.organization_id,True);field=SLOTS[owner][1][cat]
  if getattr(asset,field)==old:setattr(asset,field,r['new_expiry'])
 for prior in previous:
  prior.status='ARCHIVED'
  db.execute(text('INSERT INTO document_renewal_history(id,organization_id,previous_document_id,new_document_id,renewed_by_user_id) VALUES (:id,:org,:old,:new,:actor)'),dict(id=uuid4(),org=user.organization_id,old=prior.id,new=d.id,actor=user.id))
 if tracked_outlet is not None and cat=='OUTLET_BLUEPRINT':
  tracked_outlet.blueprint_document_id=d.id
 d.status='ACTIVE';d.etag=head.get('ETag','').strip('"')
 db.execute(text('UPDATE document_renewal_requests SET completed_at=now(),completed_by_user_id=:actor WHERE document_id=:id AND organization_id=:org'),{'actor':user.id,'id':id,'org':user.organization_id})
 db.commit();return {'message':'Renewal saved. The new document and expiry are linked to the existing record. Previous files remain in the document library.','document_id':id}
