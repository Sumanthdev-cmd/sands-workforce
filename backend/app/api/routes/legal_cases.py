from datetime import date,time
from decimal import Decimal
from typing import Annotated,Literal
from uuid import UUID,uuid4
import json
from zoneinfo import ZoneInfo
from fastapi import APIRouter,Depends,HTTPException,Query
from pydantic import BaseModel,Field,field_validator,model_validator
from sqlalchemy import text,select
from sqlalchemy.orm import Session
from app.api.dependencies.auth import CurrentUser
from app.db.session import get_db
from app.models import DocumentRecord
from app.schemas.documents import DocumentUploadRequest
from app.services.document_service import prepare_upload
from app.services.storage_service import get_s3_client
router=APIRouter(prefix='/legal-cases',tags=['Complaints and court cases'])
def manager(user:CurrentUser):
 if not any(r.code in ('ADMIN','MD') for r in user.roles):raise HTTPException(403,'Only Admin and MD can access complaints and court cases.')
 return user
Manager=Annotated[object,Depends(manager)]
DB=Annotated[Session,Depends(get_db)]
RecordKind = Literal['POLICE_COMPLAINT', 'COURT_CASE', 'FINE', 'NOTICE']


class CaseData(BaseModel):
 title:str=Field(min_length=3,max_length=200)
 kind:RecordKind
 outlet_id:UUID|None=None
 issued_on:date|None=None
 due_date:date|None=None
 fine_amount:Decimal|None=Field(default=None,gt=0,max_digits=14,decimal_places=2)

 @model_validator(mode='after')
 def validate_issuance(self):
  if self.kind in ('FINE','NOTICE') and (self.outlet_id is None or self.issued_on is None):
   raise ValueError('Select the outlet and enter the issue date.')
  if self.due_date is not None:
   if self.kind not in ('FINE','NOTICE'):
    raise ValueError('Due dates apply to fines and notices.')
   if self.issued_on is not None and self.due_date < self.issued_on:
    raise ValueError('Due date cannot be before the issue date.')
  if self.kind=='FINE' and self.fine_amount is None:
   raise ValueError('Enter the fine amount.')
  if self.kind!='FINE' and self.fine_amount is not None:
   raise ValueError('Amount applies only to a fine.')
  return self

 reference_number:str=Field('',max_length=150)
 authority:str=Field('',max_length=250)
 parties:str=Field('',max_length=5000)
 related_record:str=Field('',max_length=250)
 lawyer_name:str=Field('',max_length=150)
 lawyer_phone:str=Field('',max_length=50)
 notes:str=Field('',max_length=10000)
 status:Literal['OPEN','IN_PROGRESS','CLOSED']='OPEN'
 @field_validator('title')
 @classmethod
 def title_valid(cls,v):
  if len(v.strip())<3:raise ValueError('Enter a case title.')
  return v.strip()
class CaseEdit(CaseData):
 expected_version:int=Field(ge=1)
class HearingData(BaseModel):
 hearing_date:date
 hearing_time:time
 venue:str=Field('',max_length=300)
 notes:str=Field('',max_length=5000)
 outcome:str=Field('',max_length=5000)
 status:Literal['SCHEDULED','COMPLETED','ADJOURNED','CANCELLED']='SCHEDULED'
 @field_validator('hearing_time')
 @classmethod
 def local(cls,v):
  if v.tzinfo is not None:raise ValueError('Enter local hearing time without a timezone suffix.')
  return v
class HearingEdit(HearingData):
 expected_version:int=Field(ge=1)
class UploadData(BaseModel):
 category:Literal['COMPLAINT_FIR','NOTICE_SUMMONS','FINE_RECEIPT','EVIDENCE','COURT_ORDER','CORRESPONDENCE','OTHER']
 title:str=Field(min_length=2,max_length=200)
 file_name:str=Field(min_length=1,max_length=255)
 content_type:Literal['application/pdf','image/jpeg','image/png','image/webp']
 file_size:int=Field(gt=0,le=50_000_000)
 issue_date:date|None=None

def case(db,user,id,lock=False):
 row=db.execute(text('SELECT * FROM legal_cases WHERE id=:id AND organization_id=:org'+(' FOR UPDATE' if lock else '')),{'id':id,'org':user.organization_id}).mappings().first()
 if not row:raise HTTPException(404,'Case not found in your organisation.')
 return dict(row)
def audit(db,user,id,action,details):
 db.execute(text('INSERT INTO legal_case_audit(id,organization_id,case_id,actor_id,action,details) VALUES (:audit,:org,:id,:actor,:action,CAST(:details AS jsonb))'),{'audit':uuid4(),'org':user.organization_id,'id':id,'actor':user.id,'action':action,'details':json.dumps(details,default=str)})
OUTLET_JOIN = 'LEFT JOIN outlets o ON o.id=c.outlet_id AND o.organization_id=c.organization_id'


def validate_outlet(db,user,outlet_id):
 if outlet_id is not None and not db.scalar(text(
  'SELECT id FROM outlets WHERE id=:id AND organization_id=:org FOR KEY SHARE'
 ),{'id':outlet_id,'org':user.organization_id}):
  raise HTTPException(422,'Select an outlet from your organisation.')


@router.get('/outlet-summary')
def outlet_summary(user:Manager,db:DB):
 rows=db.execute(text("""
  SELECT o.id, o.name, o.code,
    count(c.id) FILTER (WHERE c.kind='FINE') AS fine_count,
    count(c.id) FILTER (WHERE c.kind='NOTICE') AS notice_count,
    coalesce(sum(c.fine_amount) FILTER (WHERE c.kind='FINE'),0)::text AS fine_total
  FROM outlets o
  LEFT JOIN legal_cases c ON c.outlet_id=o.id AND c.organization_id=o.organization_id
    AND c.kind IN ('FINE','NOTICE')
  WHERE o.organization_id=:org
  GROUP BY o.id, o.name, o.code
  ORDER BY lower(o.name), o.code, o.id
 """),{'org':user.organization_id}).mappings()
 return [dict(row) for row in rows]


@router.get('')
def listing(user:Manager,db:DB,search:str=Query('',max_length=100),offset:int=Query(0,ge=0),
            outlet_id:UUID|None=None,kind:RecordKind|None=None):
 term=search.strip().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
 p={'org':user.organization_id,'term':'%'+term+'%','offset':offset}
 where=f"""FROM legal_cases c {OUTLET_JOIN}
  WHERE c.organization_id=:org AND
    (c.title ILIKE :term OR c.code ILIKE :term OR c.reference_number ILIKE :term
     OR c.authority ILIKE :term OR o.name ILIKE :term OR o.code ILIKE :term)"""
 if outlet_id is not None:
  where+=' AND c.outlet_id=:outlet_id'
  p['outlet_id']=outlet_id
 if kind is not None:
  where+=' AND c.kind=:kind'
  p['kind']=kind
 total=db.scalar(text('SELECT count(*) '+where),p)
 rows=db.execute(text('SELECT c.*, o.name AS outlet_name, o.code AS outlet_code '+where+
  ' ORDER BY c.updated_at DESC,c.id LIMIT 20 OFFSET :offset'),p).mappings()
 return {'items':[dict(r) for r in rows],'total':total,'timezone':user.organization.timezone or 'Asia/Kolkata'}
@router.post('')
def create(p:CaseData,user:Manager,db:DB):
 validate_outlet(db,user,p.outlet_id)
 id=uuid4();fields=p.model_dump();code='CASE-'+id.hex[:12].upper()
 db.execute(text('INSERT INTO legal_cases(id,organization_id,code,created_by_user_id,'+','.join(fields)+') VALUES (:id,:org,:code,:actor,'+','.join(':'+k for k in fields)+')'),dict(fields,id=id,org=user.organization_id,code=code,actor=user.id))
 audit(db,user,id,'CASE_CREATED',fields);db.commit();return {'id':id,'message':'Record saved.'}
@router.get('/{id}')
def detail(id:UUID,user:Manager,db:DB):
 row=case(db,user,id);p={'id':id,'org':user.organization_id}
 if row['outlet_id'] is not None:
  outlet=db.execute(text('SELECT name,code FROM outlets WHERE id=:id AND organization_id=:org'),
   {'id':row['outlet_id'],'org':user.organization_id}).mappings().one_or_none()
  if outlet:
   row.update(outlet_name=outlet['name'],outlet_code=outlet['code'])
 row['hearings']=[dict(r) for r in db.execute(text('SELECT * FROM legal_hearings WHERE case_id=:id AND organization_id=:org ORDER BY hearing_date DESC,hearing_time DESC'),p).mappings()]
 row['documents']=[dict(r) for r in db.execute(text("SELECT id,title,category,file_name,status,issue_date,created_at FROM document_records WHERE owner_type='LEGAL_CASE' AND owner_id=:id AND organization_id=:org AND status!='UPLOAD_PENDING' ORDER BY category,created_at DESC"),p).mappings()]
 row['history']=[dict(r) for r in db.execute(text('SELECT a.action,a.details,a.created_at,u.employee_code AS actor FROM legal_case_audit a JOIN users u ON u.id=a.actor_id AND u.organization_id=a.organization_id WHERE a.case_id=:id AND a.organization_id=:org ORDER BY a.created_at DESC LIMIT 100'),p).mappings()]
 row['reminders']=[dict(r) for r in db.execute(text('SELECT r.hearing_id,r.hearing_version,r.stage,r.created_at,u.employee_code AS recipient FROM legal_hearing_reminders r JOIN legal_hearings h ON h.id=r.hearing_id JOIN users u ON u.id=r.recipient_id AND u.organization_id=h.organization_id WHERE h.case_id=:id AND h.organization_id=:org ORDER BY r.created_at DESC LIMIT 100'),p).mappings()]
 return row
@router.patch('/{id}')
def edit(id:UUID,p:CaseEdit,user:Manager,db:DB):
 old=case(db,user,id,True)
 if old['version']!=p.expected_version:raise HTTPException(409,'Case changed. Refresh before saving.')
 validate_outlet(db,user,p.outlet_id)
 fields=p.model_dump(exclude={'expected_version'})
 db.execute(text('UPDATE legal_cases SET '+','.join(k+'=:'+k for k in fields)+',version=version+1,updated_at=now() WHERE id=:id AND organization_id=:org'),dict(fields,id=id,org=user.organization_id))
 audit(db,user,id,'CASE_UPDATED',{'before':old,'after':fields});db.commit();return {'message':'Case changes saved.'}
@router.post('/{id}/hearings')
def add_hearing(id:UUID,p:HearingData,user:Manager,db:DB):
 old=case(db,user,id,True)
 if old['status']=='CLOSED':raise HTTPException(409,'Reopen the case before adding a hearing.')
 zone=user.organization.timezone or 'Asia/Kolkata';ZoneInfo(zone)
 hid=uuid4();fields=p.model_dump()
 db.execute(text('INSERT INTO legal_hearings(id,organization_id,case_id,created_by_user_id,timezone,'+','.join(fields)+') VALUES (:hid,:org,:id,:actor,:zone,'+','.join(':'+k for k in fields)+')'),dict(fields,hid=hid,id=id,org=user.organization_id,actor=user.id,zone=zone))
 audit(db,user,id,'HEARING_ADDED',dict(fields,hearing_id=hid,timezone=zone));db.commit();return {'message':'Hearing saved. Admin and MD reminders are scheduled.','id':hid}
@router.patch('/{id}/hearings/{hearing_id}')
def edit_hearing(id:UUID,hearing_id:UUID,p:HearingEdit,user:Manager,db:DB):
 c=case(db,user,id,True)
 old=db.execute(text('SELECT * FROM legal_hearings WHERE id=:hid AND case_id=:id AND organization_id=:org FOR UPDATE'),{'hid':hearing_id,'id':id,'org':user.organization_id}).mappings().first()
 if not old:raise HTTPException(404,'Hearing not found.')
 if old['version']!=p.expected_version:raise HTTPException(409,'Hearing changed. Refresh before saving.')
 if c['status']=='CLOSED' and p.status=='SCHEDULED':raise HTTPException(409,'Reopen the case before scheduling a hearing.')
 fields=p.model_dump(exclude={'expected_version'})
 changed=any(fields[k]!=old[k] for k in ('hearing_date','hearing_time','status','venue'))
 db.execute(text('UPDATE legal_hearings SET '+','.join(k+'=:'+k for k in fields)+',version=version+1,reminder_version=reminder_version+:bump,updated_at=now() WHERE id=:hid AND case_id=:id AND organization_id=:org'),dict(fields,bump=int(changed),hid=hearing_id,id=id,org=user.organization_id))
 audit(db,user,id,'HEARING_UPDATED',{'before':dict(old),'after':fields});db.commit();return {'message':'Hearing updated. Reminder schedule uses the current hearing details.'}
@router.post('/{id}/documents/prepare')
def upload(id:UUID,p:UploadData,user:Manager,db:DB):
 case(db,user,id)
 return prepare_upload(db,user=user,payload=DocumentUploadRequest(owner_type='LEGAL_CASE',owner_id=id,category='LEGAL_'+p.category,title=p.title,file_name=p.file_name,content_type=p.content_type,file_size=p.file_size,issue_date=p.issue_date,is_confidential=True))
@router.post('/{id}/documents/{doc_id}/finish')
def finish_upload(id:UUID,doc_id:UUID,user:Manager,db:DB):
 case(db,user,id,True)
 d=db.scalar(select(DocumentRecord).where(DocumentRecord.id==doc_id,DocumentRecord.organization_id==user.organization_id,DocumentRecord.owner_type=='LEGAL_CASE',DocumentRecord.owner_id==id).with_for_update())
 if not d:raise HTTPException(404,'Case document not found.')
 if d.status=='ACTIVE':return {'message':'Document already saved.'}
 if d.status!='UPLOAD_PENDING':raise HTTPException(409,'Document is not awaiting upload.')
 try:head=get_s3_client().head_object(Bucket=d.s3_bucket,Key=d.s3_key)
 except Exception as exc:raise HTTPException(409,'File upload could not be verified. Retry after upload finishes.') from exc
 if head.get('ContentLength')!=d.file_size:raise HTTPException(422,'Uploaded file size does not match.')
 d.status='ACTIVE';d.etag=head.get('ETag','').strip('"');audit(db,user,id,'DOCUMENT_ADDED',{'document_id':d.id,'title':d.title,'category':d.category});db.commit();return {'message':'Supporting document saved to this case.'}
