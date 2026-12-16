from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    StringConstraints,
    field_validator,
    model_validator,
)

Provider = Literal["chatgpt", "claude", "gemini"]
DisplayName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


def _strip(value):
    return value.strip() if isinstance(value, str) else value


class AccountCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    provider: Provider
    email: EmailStr
    display_name: DisplayName

    _strip_email = field_validator("email", mode="before")(_strip)


class AccountUpdate(BaseModel):
    """Only the name and email can be edited; the provider and ID are fixed."""

    model_config = ConfigDict(extra="forbid")

    email: EmailStr | None = None
    display_name: DisplayName | None = None

    _strip_email = field_validator("email", mode="before")(_strip)

    @model_validator(mode="after")
    def at_least_one_field(self):
        if self.email is None and self.display_name is None:
            raise ValueError("Provide an email or a display_name to update.")
        return self


class AccountOut(BaseModel):
    id: str
    provider: Provider
    email: str
    display_name: str
    created_at: str
    updated_at: str