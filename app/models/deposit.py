
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Numeric,
    String,
    UniqueConstraint,
    func
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Deposit(Base):
    __tablename__ = "deposits"

    __table_args__ = (
        UniqueConstraint(
            "provider_transaction_id",
            name="uq_deposits_provider_transaction_id"
        ),
        UniqueConstraint(
            "provider_reference",
            name="uq_deposits_provider_reference"
        ),
        UniqueConstraint(
            "payment_reference",
            name="uq_deposits_payment_reference"
        ),
        CheckConstraint(
            "amount > 0",
            name="check_deposit_amount_positive"
        ),
        CheckConstraint(
            "status IN ('pending', 'successful', 'failed')",
            name="check_deposit_status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=False,
        index=True
    )

    dedicated_account_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("dedicated_accounts.id"),
        nullable=True,
        index=True
    )

    provider: Mapped[str] = mapped_column(
        String(30),
        default="flutterwave",
        server_default="flutterwave",
        nullable=False
    )

    provider_transaction_id: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True
    )

    provider_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    payment_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="NGN",
        server_default="NGN",
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        server_default="pending",
        nullable=False
    )

    verified_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
