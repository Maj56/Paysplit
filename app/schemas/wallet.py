
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class WalletCreate(BaseModel):
    name: str = Field(
        min_length=3,
        max_length=100
    )

    currency: str = Field(
        default="NGN",
        min_length=3,
        max_length=3
    )


class WalletResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    balance: Decimal
    currency: str
    is_main: bool
    created_at: datetime
