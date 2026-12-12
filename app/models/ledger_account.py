
import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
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


class LedgerAccount(Base):
    __tablename__ = "ledger_accounts"

    __table_args__ = (
        CheckConstraint(
            "balance_kobo >= 0",
            name="check_ledger_balance_nonnegative"
        ),
        CheckConstraint(
            "normal_balance IN ('debit', 'credit')",
            name="check_ledger_normal_balance"
        ),
        CheckConstraint(
            "currency = upper(currency) AND length(currency) = 3",
            name="check_ledger_currency_format"
        ),
        UniqueConstraint(
            "wallet_id",
            name="uq_ledger_accounts_wallet_id"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        primary_key=True,
        default=uuid.uuid4
    )

    user_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("users.id"),
        nullable=True,
        index=True
    )

    wallet_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey(
            "wallets.id",
            name="fk_ledger_accounts_wallet_id_wallets",
            ondelete="RESTRICT"
        ),
        nullable=True
    )

    name: Mapped[str] = mapped_column(
        String(150),
        nullable=False
    )

    account_type: Mapped[str] = mapped_column(
        String(30),
        nullable=False
    )

    normal_balance: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    balance_kobo: Mapped[int] = mapped_column(
        BigInteger,
        default=0,
        server_default="0",
        nullable=False
    )

    currency: Mapped[str] = mapped_column(
        String(3),
        default="NGN",
        server_default="NGN",
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
