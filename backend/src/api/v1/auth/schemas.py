from pydantic import BaseModel
from typing import Optional
from domain.models import UserRole

class UserInfo(BaseModel):
    user_id: str
    email: str
    role: UserRole
    google_id: Optional[str] = None
    business_application_status: str | None = None

class GoogleNonceResponse(BaseModel):
    nonce: str

class GoogleSignInRequest(BaseModel):
    credential: str

class GoogleSignInResponse(BaseModel):
    user_id: str
    email: str
    role: UserRole
    state: str = "signed_in"
