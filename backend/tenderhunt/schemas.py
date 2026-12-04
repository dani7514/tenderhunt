from datetime import date, datetime

from pydantic import BaseModel, ConfigDict


class TenderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    source: str
    url: str
    title: str
    notice_type: str
    category: str | None
    method: str | None
    buyer: str | None
    country: str | None
    location: str | None
    reference: str | None
    project: str | None
    published_on: date | None
    deadline: datetime | None
    deadline_note: str | None


class TenderDetail(TenderOut):
    text: str
    contact: dict


class TenderPage(BaseModel):
    total: int
    items: list[TenderOut]
