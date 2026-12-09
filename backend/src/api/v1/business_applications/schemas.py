import datetime

from pydantic import BaseModel, ConfigDict


class BusinessApplicationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    first_name: str
    last_name: str
    dni: str
    street_line_1: str
    city: str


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
