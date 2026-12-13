from datetime import date
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter,Depends,Query
from pydantic import BaseModel,Field,field_validator,model_validator
from sqlalchemy.orm import Session
from app.api.dependencies.auth import CurrentUser
from app.db.session import get_db
from app.services import document_renewal_service as service
router=APIRouter(prefix='/document-renewals',tags=['Document renewals'])
DB=Annotated[Session,Depends(get_db)]
class Start(BaseModel):
 source_type:str
 source_id:UUID
 category:str=Field(min_length=2,max_length=60)
 expected_expiry_date:date
 expiry_date:date
 issue_date:date|None=None
 file_name:str=Field(min_length=1,max_length=255)
 file_size:int=Field(gt=0,le=50_000_000)
 content_type:str
 @field_validator('content_type')
 @classmethod
 def content(cls,v):
  if v not in ['application/pdf','image/jpeg','image/png','image/webp']:raise ValueError('Choose a PDF, JPEG, PNG or WebP file.')
  return v
 @model_validator(mode='after')
 def dates(self):
  if self.issue_date and self.issue_date>self.expiry_date:raise ValueError('Issue date must not follow expiry date.')
  return self
@router.get('')
def listing(user:CurrentUser,db:DB,days:int=Query(90,ge=0,le=365)):
 return service.due_items(db,user,days)
@router.post('/prepare')
def prepare(p:Start,user:CurrentUser,db:DB):return service.start(db,user,p)
@router.post('/{document_id}/finish')
def finish(document_id:UUID,user:CurrentUser,db:DB):return service.finish(db,user,document_id)
