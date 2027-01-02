from datetime import date

from pydantic import BaseModel, ConfigDict, Field, StrictBool

from api.v1.customers.schemas import MAX_PHONE
from domain.profile import MAX_NAME_LENGTH

# ISO date, YYYY-MM-DD.
MAX_BIRTHDATE_LENGTH = 10
# Raw input before normalizing to E.164, same cap as customer phones.
MAX_PHONE_INPUT_LENGTH = MAX_PHONE


class ProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    last_name: str | None = Field(default=None, max_length=MAX_NAME_LENGTH)
    birthdate: str | None = Field(default=None, max_length=MAX_BIRTHDATE_LENGTH)
    phone: str | None = Field(default=None, max_length=MAX_PHONE_INPUT_LENGTH)
    # US-MAIL-01 S7: the switch in My account.
    order_status_emails: StrictBool | None = None


class ProfileResponse(BaseModel):
    first_name: str | None
    last_name: str | None
    birthdate: date | None
    phone: str | None
    onboarding_complete: bool
    order_status_emails: bool = True
