
from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    model_validator
)


class SplitRuleCreate(BaseModel):
    name: str = Field(
        min_length=2,
        max_length=100
    )

    allocation_type: Literal["percentage", "fixed"]

    amount: Decimal = Field(
        gt=0,
        max_digits=18,
        decimal_places=2
    )

    priority: int = Field(
        default=1,
        ge=1
    )

    is_active: bool = True

    wallet_id: UUID | None = None

    beneficiary_id: UUID | None = None

    @model_validator(mode="after")
    def validate_split_rule(self):

        if (
            self.wallet_id is None
            and self.beneficiary_id is None
        ):
            raise ValueError(
                "A split rule must have a destination"
            )

        if (
            self.wallet_id is not None
            and self.beneficiary_id is not None
        ):
            raise ValueError(
                "A split rule cannot have two destinations"
            )

        if (
            self.allocation_type == "percentage"
            and self.amount > Decimal("100")
        ):
            raise ValueError(
                "Percentage allocation cannot exceed 100"
            )

        return self


class SplitRuleUpdate(BaseModel):
    name: str | None = Field(
        default=None,
        min_length=2,
        max_length=100
    )

    allocation_type: Literal[
        "percentage",
        "fixed"
    ] | None = None

    amount: Decimal | None = Field(
        default=None,
        gt=0,
        max_digits=18,
        decimal_places=2
    )

    priority: int | None = Field(
        default=None,
        ge=1
    )

    is_active: bool | None = None


class SplitRuleResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    allocation_type: str
    amount: Decimal
    priority: int
    is_active: bool
    wallet_id: UUID | None
    beneficiary_id: UUID | None
    created_at: datetime


class ManualSplitRequest(BaseModel):
    source_reference: str = Field(
        min_length=1,
        max_length=150
    )

    amount: Decimal = Field(
        gt=0,
        max_digits=18,
        decimal_places=2
    )
