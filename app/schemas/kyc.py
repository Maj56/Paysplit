
import re
from datetime import date
from typing import Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
    model_validator
)


def normalize_phone_number(
    phone_number: str,
    country_code: str
) -> str:
    phone = re.sub(r"[\s\-()]", "", phone_number)
    code = re.sub(r"[\s\-()]", "", country_code)

    if not re.fullmatch(r"\+[1-9][0-9]{0,2}", code):
        raise ValueError("Enter a valid country calling code.")

    if phone.startswith("00"):
        phone = "+" + phone[2:]

    if phone.startswith("+"):
        normalized = phone

    else:
        if not re.fullmatch(r"[0-9]+", phone):
            raise ValueError("Enter a valid phone number.")

        if phone.startswith("0"):
            phone = phone[1:]

        normalized = code + phone

    if not re.fullmatch(r"\+[1-9][0-9]{7,14}", normalized):
        raise ValueError(
            "Enter a valid international phone number."
        )

    return normalized


class KYCSubmitRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    identity_type: Literal["bvn", "nin"]

    identity_number: str = Field(
        min_length=11,
        max_length=11,
        pattern=r"^[0-9]{11}$"
    )

    first_name: str = Field(
        min_length=2,
        max_length=100
    )

    last_name: str = Field(
        min_length=2,
        max_length=100
    )

    date_of_birth: date

    country_code: str = Field(
        default="+234",
        min_length=2,
        max_length=4
    )

    phone_number: str = Field(
        min_length=7,
        max_length=20
    )

    @model_validator(mode="after")
    def normalize_phone(self):
        self.phone_number = normalize_phone_number(
            self.phone_number,
            self.country_code
        )

        return self


class DedicatedAccountProvisionRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    identity_type: Literal["bvn", "nin"]

    identity_number: str = Field(
        min_length=11,
        max_length=11,
        pattern=r"^[0-9]{11}$"
    )

    first_name: str = Field(
        min_length=2,
        max_length=100
    )

    last_name: str = Field(
        min_length=2,
        max_length=100
    )

    date_of_birth: date

    country_code: str = Field(
        default="+234",
        min_length=2,
        max_length=4
    )

    phone_number: str = Field(
        min_length=7,
        max_length=20
    )

    @model_validator(mode="after")
    def normalize_phone(self):
        self.phone_number = normalize_phone_number(
            self.phone_number,
            self.country_code
        )

        return self


class KYCResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    message: str

    kyc_status: Literal[
        "pending",
        "verified",
        "rejected",
        "review"
    ]

    account_status: Literal[
        "pending",
        "active",
        "failed"
    ] | None = None

    account_number: str | None = None

    account_name: str | None = None

    bank_name: str | None = None
