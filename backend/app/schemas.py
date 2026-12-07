from datetime import date
from typing import Literal
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    field_validator,
    model_validator,
)

Language = Literal["fr", "en", "ar"]
Emotion = Literal["joy", "sadness", "anger", "fear", "surprise", "disgust"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Credentials(Strict):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=10, max_length=128)

    @field_validator("email")
    @classmethod
    def email_format(cls, value):
        value = value.strip().lower()
        if (
            value.count("@") != 1
            or "." not in value.split("@")[1]
            or any(c.isspace() for c in value)
        ):
            raise ValueError("Invalid email address")
        return value


class Register(Credentials):
    display_name: str = Field(min_length=1, max_length=80)
    language: Language = "fr"
    timezone: str = "Africa/Casablanca"

    @field_validator("timezone")
    @classmethod
    def zone(cls, value):
        try:
            ZoneInfo(value)
        except ZoneInfoNotFoundError:
            raise ValueError("Unknown timezone")
        return value


class Profile(Strict):
    display_name: str = Field(min_length=1, max_length=80)
    language: Language


class Consents(Strict):
    analysis_enabled: bool
    sync_enabled: bool


class ConfirmPassword(Strict):
    password: SecretStr = Field(max_length=128)


class EntryData(Strict):
    title: str = Field(default="", max_length=160)
    text: str = Field(min_length=1, max_length=20000, repr=False)
    language: Language = "fr"
    journal_date: date
    self_rating: int | None = Field(default=None, ge=1, le=5)
    stress: int | None = Field(default=None, ge=0, le=10)
    energy: int | None = Field(default=None, ge=0, le=10)
    sleep_hours: int | None = Field(default=None, ge=0, le=24)
    tags: list[str] = Field(default_factory=list, max_length=10)
    declared_emotions: list[Emotion] = Field(default_factory=list, max_length=6)

    @field_validator("text")
    @classmethod
    def not_blank(cls, value):
        if not value.strip():
            raise ValueError("Journal text cannot be blank")
        return value

    @field_validator("tags")
    @classmethod
    def valid_tags(cls, values):
        result = list(dict.fromkeys(x.strip() for x in values if x.strip()))
        if any(len(x) > 32 for x in result):
            raise ValueError("Tag is too long")
        return result


class EntryCreate(Strict):
    id: UUID = Field(default_factory=uuid4)
    mutation_id: UUID = Field(default_factory=uuid4)
    data: EntryData


class EntryUpdate(Strict):
    expected_version: int = Field(ge=1)
    mutation_id: UUID = Field(default_factory=uuid4)
    data: EntryData


class EntryDelete(Strict):
    expected_version: int = Field(ge=1)
    mutation_id: UUID = Field(default_factory=uuid4)


class Period(Strict):
    start: date
    end: date

    @model_validator(mode="after")
    def ordered(self):
        if self.start > self.end or (self.end - self.start).days > 365:
            raise ValueError("Invalid period; maximum 366 days")
        return self


class AssistantRequest(Strict):
    query: str = Field(min_length=1, max_length=2000, repr=False)
    language: Language = "fr"
    period: Period
    comparison_period: Period | None = None
    search_term: str | None = Field(default=None, max_length=200, repr=False)


class SyncChange(Strict):
    mutation_id: UUID
    entry_id: UUID
    operation: Literal["create", "update", "delete"]
    expected_version: int = Field(ge=0)
    data: EntryData | None = None

    @model_validator(mode="after")
    def operation_fields(self):
        if self.operation == "create" and self.expected_version != 0:
            raise ValueError("Create requires version zero")
        if self.operation != "create" and self.expected_version < 1:
            raise ValueError("Existing entry version required")
        if self.operation != "delete" and self.data is None:
            raise ValueError("Entry data required")
        if self.operation == "delete" and self.data is not None:
            raise ValueError("Delete cannot carry journal data")
        return self


class SyncRequest(Strict):
    after: int = Field(default=0, ge=0)
    page_size: int = Field(default=100, ge=1, le=100)
    changes: list[SyncChange] = Field(default_factory=list, max_length=100)
