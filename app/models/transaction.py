
import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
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


class Transaction(Base):
    __tablename__ = "transactions"

    __table_args__ = (
        CheckConstraint(
            "amount > 0",
            name="check_transaction_amount_positive"
        ),
        CheckConstraint(
            "status IN ('pending', 'successful', 'failed')",
            name="check_transaction_status"
        ),
        CheckConstraint(
            "reservation_status IN "
            "('not_reserved', 'reserved', 'settled', 'released')",
            name="check_transaction_reservation_status"
        ),
        CheckConstraint(
            "reservation_status != 'reserved' OR wallet_id IS NOT NULL",
            name="check_transaction_reserved_wallet"
        ),
        UniqueConstraint(
            "idempotency_key",
            name="uq_transaction_idempotency_key"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    split_run_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("split_runs.id"),
        nullable=False,
        index=True
    )

    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("wallets.id", ondelete="RESTRICT"),
        nullable=True,
        index=True
    )

    idempotency_key: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    transaction_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    destination_reference: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    amount: Mapped[Decimal] = mapped_column(
        Numeric(18, 2),
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="NGN",
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False
    )

    reservation_status: Mapped[str] = mapped_column(
        String(20),
        default="not_reserved",
        server_default="not_reserved",
        nullable=False
    )

    transfer_submission_attempted: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False
    )

    provider_reference: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True,
        unique=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
