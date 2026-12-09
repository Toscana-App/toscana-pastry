from datetime import date

from pydantic import BaseModel, ConfigDict


class ProfileUpdate(BaseModel):

    model_config = ConfigDict(extra="forbid")

    first_name: str | None = None
    last_name: str | None = None
    birthdate: str | None = None
    phone: str | None = None


class ProfileResponse(BaseModel):

    first_name: str | None
    last_name: str | None
    birthdate: date | None
    phone: str | None
    onboarding_complete: bool