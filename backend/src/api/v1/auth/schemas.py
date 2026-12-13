from pydantic import BaseModel, ConfigDict, Field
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

# Google ID tokens are a JWT of about 1 KB. Not from the database: a bound
# against abuse with room for longer tokens (US-SEC-14).
MAX_GOOGLE_CREDENTIAL_LENGTH = 4096


class GoogleSignInRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    credential: str = Field(..., max_length=MAX_GOOGLE_CREDENTIAL_LENGTH)

class GoogleSignInResponse(BaseModel):
    user_id: str
    email: str
    role: UserRole
    state: str = "signed_in"
