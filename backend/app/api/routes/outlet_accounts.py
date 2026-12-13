from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.api.dependencies.auth import CurrentUser
from app.db.session import get_db
from app.services import outlet_accounts as service

router=APIRouter(prefix="/outlet-accounts",tags=["Outlet accounts"])
DB=Annotated[Session,Depends(get_db)]
Amount=Annotated[Decimal,Field(ge=0,max_digits=14,decimal_places=2,allow_inf_nan=False)]

class SalesEntry(BaseModel):
    outlet_id:UUID
    sale_date:date
    pos_amount:Amount
    parcel_amount:Amount
    expected_version:int=Field(default=0,ge=0)

class Confirmation(BaseModel):
    expected_version:int=Field(ge=1)

@router.get("/managers")
def managers(user:CurrentUser,db:DB):
    return service.manager_options(db,user)

@router.get("/assignments")
def assignments(user:CurrentUser,db:DB,day:date):
    return service.outlets_for_day(db,user,day)

@router.get("/daily-sales")
def daily_sales(user:CurrentUser,db:DB,day:date):
    return service.list_sales(db,user,day)

@router.post("/daily-sales")
def enter_sales(p:SalesEntry,user:CurrentUser,db:DB):
    return service.submit_sale(db,user,p)

@router.post("/daily-sales/{outlet_id}/{sale_date}/confirm")
def confirm_sales(outlet_id:UUID,sale_date:date,p:Confirmation,user:CurrentUser,db:DB):
    return service.confirm(db,user,outlet_id,sale_date,p.expected_version)

class CorrectionRequest(BaseModel):
    expected_version:int=Field(ge=1)
    pos_amount:Amount
    parcel_amount:Amount
    reason:str=Field(min_length=1,max_length=2000)

class CorrectionReview(BaseModel):
    approve:bool
    reason:str=Field(default="",max_length=2000)

@router.post("/daily-sales/{outlet_id}/{sale_date}/corrections")
def request_correction(outlet_id:UUID,sale_date:date,p:CorrectionRequest,user:CurrentUser,db:DB):
    return service.request_correction(db,user,outlet_id,sale_date,p)

@router.post("/daily-sales/{outlet_id}/{sale_date}/corrections/{correction_id}/review")
def review_correction(outlet_id:UUID,sale_date:date,correction_id:UUID,p:CorrectionReview,user:CurrentUser,db:DB):
    return service.review_correction(db,user,outlet_id,sale_date,correction_id,p)
