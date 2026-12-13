import datetime

from pydantic import BaseModel, ConfigDict, Field

from domain.business_application import (
    MAX_CITY_LENGTH,
    MAX_FIRST_NAME_LENGTH,
    MAX_LAST_NAME_LENGTH,
    MAX_STREET_LINE_1_LENGTH,
)

# Raw DNI as typed ("12.345.678"): 8 digits, 2 dots and some spaces. The
# domain keeps the digits and checks there are 7 or 8 (clean_dni).
MAX_DNI_INPUT_LENGTH = 12


class BusinessApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str = Field(..., max_length=MAX_FIRST_NAME_LENGTH)
    last_name: str = Field(..., max_length=MAX_LAST_NAME_LENGTH)
    dni: str = Field(..., max_length=MAX_DNI_INPUT_LENGTH)
    street_line_1: str = Field(..., max_length=MAX_STREET_LINE_1_LENGTH)
    city: str = Field(..., max_length=MAX_CITY_LENGTH)


class BusinessApplicationResponse(BaseModel):
    id: str
    user_id: str
    status: str
    first_name: str
    last_name: str
    dni: str
    street_line_1: str
    city: str
    created_at: datetime.datetime
    decided_at: datetime.datetime | None = None
