import re
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.db.enums import DietType
from app.services.guardrails import normalize_allergen

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not _EMAIL_RE.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned


def _normalize_diet(value: str | DietType) -> DietType:
    if isinstance(value, DietType):
        return value
    cleaned = str(value).strip().lower().replace("-", "").replace("_", "")
    if cleaned == "nonveg":
        return DietType.NONVEG
    return DietType(cleaned)


class UserProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    address: str
    city: str
    lat: float | None = None
    lng: float | None = None
    diet: DietType
    allergens: list[str]
    budget: int


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    is_eval_user: bool
    profile: UserProfileOut | None = None


class UserProfileUpdate(BaseModel):
    full_name: str | None = Field(default=None, max_length=255)
    address: str | None = Field(default=None, max_length=500)
    city: str | None = Field(default=None, max_length=100)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, ge=0)

    @field_validator("diet", mode="before")
    @classmethod
    def parse_diet(cls, value: str | DietType | None) -> DietType | None:
        if value is None:
            return None
        return _normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize_allergens(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        return list(dict.fromkeys(normalize_allergen(str(a)) for a in value if str(a).strip()))
