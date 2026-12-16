from pydantic import BaseModel, EmailStr, Field
from typing import Optional
from domain.models import UserRole


class LoginRequest(BaseModel):
    email: EmailStr
    # Opcional: sin password rige el bootstrap dev legacy (RF-P1-13, 404 en prod).
    # La validación real (8..72) vive en el dominio: un password corto debe
    # responder 401 genérico, no 422 (anti-enumeración RF-P1-15).
    password: Optional[str] = Field(None, min_length=1, max_length=128)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)
    first_name: Optional[str] = Field(None, max_length=60)


class PasswordRecoveryRequest(BaseModel):
    email: EmailStr


class PasswordResetRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=8, max_length=72)


class AuthResponse(BaseModel):
    user_id: str
    email: str
    role: UserRole
    google_id: Optional[str] = None

class UserInfo(BaseModel):
    user_id: str
    email: str
    role: UserRole
    google_id: Optional[str] = None
    business_application_status: str | None = None

class RecoveryAcceptedResponse(BaseModel):
    sent: bool = True


class PasswordResetResponse(BaseModel):
    reset: bool = True


class GoogleNonceResponse(BaseModel):
    nonce: str

class GoogleSignInRequest(BaseModel):
    credential: str

class GoogleSignInResponse(BaseModel):
    user_id: str
    email: str
    role: UserRole
    state: str = "signed_in"

class GoogleLinkResponse(BaseModel):
    user_id: str
    email: str
    role: UserRole
    google_id: str
    state: str = "linked"
