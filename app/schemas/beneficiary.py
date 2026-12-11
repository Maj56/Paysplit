
from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field



class BeneficiaryCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=100
    )

    bank_name: str = Field(
        min_length=2,
        max_length=100
    )

    account_number: str = Field(
        min_length=10,
        max_length=10,
        pattern=r"^[0-9]{10}$"
    )


class BeneficiaryUpdate(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100
    )

class BeneficiaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    bank_name: str
    account_number_masked: str
    account_name: str
    created_at: datetime


class AccountVerificationRequest(BaseModel):
    bank_name: str = Field(
        min_length=2,
        max_length=100
    )

    account_number: str = Field(
        min_length=10,
        max_length=10,
        pattern=r"^[0-9]{10}$"
    )
