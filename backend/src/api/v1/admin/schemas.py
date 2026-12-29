import datetime
from typing import List, Optional

from pydantic import BaseModel

from domain.models import UserRole


class AdminUserItem(BaseModel):
    user_id: str
    email: str
    role: UserRole
    google_id: Optional[str] = None


class UserListResponse(BaseModel):
    total: int
    users: List[AdminUserItem]


class BusinessApplicationItem(BaseModel):
    id: str
    user_id: str
    email: Optional[str] = None
    first_name: str
    last_name: str
    dni: str
    street_line_1: str
    city: str
    status: str
    created_at: datetime.datetime


class BusinessApplicationListResponse(BaseModel):
    total: int
    applications: List[BusinessApplicationItem]


class BusinessApplicationDecisionResponse(BaseModel):
    id: str
    status: str
