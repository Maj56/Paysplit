
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class DedicatedAccount(Base):
    __tablename__ = "dedicated_accounts"

    __table_args__ = (
        CheckConstraint(
            "status IN ('pending', 'active', 'failed')",
            name="check_dedicated_account_status"
        ),
        UniqueConstraint(
            "user_id",
            name="uq_dedicated_account_user"
        ),
        UniqueConstraint(
            "account_number",
            name="uq_dedicated_account_number"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False
    )

    provider: Mapped[str] = mapped_column(
        String(50),
        default="flutterwave",
        nullable=False
    )

    provider_reference: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True,
        unique=True
    )

    provider_customer_id: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    account_number: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
    )

    account_name: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
    )

    bank_name: Mapped[str | None] = mapped_column(
        String(150),
        nullable=True
    )

    bank_code: Mapped[str | None] = mapped_column(
        String(20),
        nullable=True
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
