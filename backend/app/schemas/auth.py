from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class Profile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    address: str | None = None
    city: str
    diet: Literal["veg", "jain", "eggetarian", "nonveg"]
    allergens: list[str] = Field(default_factory=list)
    budget: int = Field(500, gt=0)

    @field_validator("allergens")
    @classmethod
    def normalise(cls, v: list[str]) -> list[str]:
        return [a.strip().lower() for a in v]


class Signup(Profile):
    email: str
    password: str = Field(min_length=8)


class Login(BaseModel):
    email: str
    password: str
