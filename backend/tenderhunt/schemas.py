from datetime import date, datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, field_validator

from tenderhunt.profiles import CATEGORIES, REGIONS, clean_terms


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


class CompanyIn(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(min_length=10, max_length=2000, description="What the company sells or does")
    keywords: list[Annotated[str, Field(max_length=80)]] = Field(min_length=1, max_length=40)
    exclude: list[Annotated[str, Field(max_length=80)]] = Field(default_factory=list, max_length=40)
    categories: list[str] = Field(default_factory=list)
    regions: list[str] = Field(default_factory=list)

    @field_validator("keywords", "exclude")
    @classmethod
    def tidy_terms(cls, terms: list[str]) -> list[str]:
        return clean_terms(terms)

    @field_validator("keywords")
    @classmethod
    def need_keywords(cls, terms: list[str]) -> list[str]:
        if not terms:
            raise ValueError("give at least one keyword")
        return terms

    @field_validator("categories")
    @classmethod
    def known_categories(cls, values: list[str]) -> list[str]:
        unknown = [value for value in values if value not in CATEGORIES]
        if unknown:
            raise ValueError(f"unknown categories {unknown}; choose from {list(CATEGORIES)}")
        return list(dict.fromkeys(values))

    @field_validator("regions")
    @classmethod
    def known_regions(cls, values: list[str]) -> list[str]:
        unknown = [value for value in values if value not in REGIONS]
        if unknown:
            raise ValueError(f"unknown regions {unknown}; choose from {list(REGIONS)}")
        return list(dict.fromkeys(values))


class CompanyOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    description: str
    keywords: list[str]
    exclude: list[str]
    categories: list[str]
    regions: list[str]
    created_at: datetime
    updated_at: datetime


class CompanyCreated(CompanyOut):
    edit_token: str = Field(description="Secret key to change or delete this profile. Shown only once: keep it.")


class CandidateOut(BaseModel):
    tender: TenderOut
    score: int
    matched: list[str]


class ProfileOptions(BaseModel):
    categories: list[str]
    regions: list[str]


class MatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    tender: TenderOut
    verdict: str
    reason: str
    score: int
    matched: list[str]
    model: str
    judged_at: datetime


class MatchRun(BaseModel):
    judged: int
    fit: int
    maybe: int
    no: int
    left: int = Field(description="Candidates not judged this time (AI busy or limit reached); they wait for the next run")


class TelegramLinkOut(BaseModel):
    url: str = Field(description="Open on a phone with Telegram and press Start; works once, for one hour")
    expires_at: datetime


class TelegramStatus(BaseModel):
    connected: bool
    linked_at: datetime | None = None
