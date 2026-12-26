from pydantic import BaseModel, Field, field_validator

from app.db.enums import DietType
from app.schemas.user import UserOut, _normalize_diet, _normalize_email
from app.services.guardrails import normalize_allergen


class SignupRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=6, max_length=128)
    full_name: str = Field(default="", max_length=255)
    city: str = Field(default="Bengaluru", max_length=100)
    address: str = Field(default="", max_length=500)
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)
    diet: DietType = DietType.VEG
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(default=500, ge=0)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)

    @field_validator("diet", mode="before")
    @classmethod
    def parse_diet(cls, value: str | DietType) -> DietType:
        return _normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize_allergens(cls, value: list[str] | None) -> list[str]:
        if not value:
            return []
        return list(dict.fromkeys(normalize_allergen(str(a)) for a in value if str(a).strip()))


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _normalize_email(value)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class EvalTokenRequest(BaseModel):
    diet: DietType = DietType.VEG
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", max_length=100)
    budget: int = Field(default=500, ge=0)
    address: str | None = Field(default=None, max_length=500)

    @field_validator("diet", mode="before")
    @classmethod
    def parse_diet(cls, value: str | DietType) -> DietType:
        return _normalize_diet(value)

    @field_validator("allergens", mode="before")
    @classmethod
    def normalize_allergens(cls, value: list[str] | None) -> list[str]:
        if not value:
            return []
        return list(dict.fromkeys(normalize_allergen(str(a)) for a in value if str(a).strip()))


class EvalTokenResponse(BaseModel):
    token: str
    user_id: str
    city: str
    diet: DietType
    allergens: list[str]
    budget: int
