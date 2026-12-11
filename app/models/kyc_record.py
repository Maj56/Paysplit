
import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    UniqueConstraint,
    func
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class KYCRecord(Base):
    __tablename__ = "kyc_records"

    __table_args__ = (
        CheckConstraint(
            "identity_type IN ('bvn', 'nin')",
            name="check_kyc_identity_type"
        ),
        CheckConstraint(
            "status IN ('pending', 'verified', 'rejected', 'review')",
            name="check_kyc_record_status"
        ),
        UniqueConstraint(
            "identity_fingerprint",
            name="uq_kyc_identity_fingerprint"
        ),
        Index(
            "ix_kyc_records_user_created",
            "user_id",
            "created_at"
        ),
        Index(
            "ix_kyc_records_person_fingerprint",
            "person_fingerprint"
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
        nullable=False,
        index=True
    )

    identity_type: Mapped[str] = mapped_column(
        String(10),
        nullable=False
    )

    # Keyed HMAC fingerprint of the BVN or NIN.
    # Never store the raw identity number here.
    identity_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False
    )

    # Keyed fingerprint of normalized personal details.
    # Used to identify possible cross-identity matches for review.
    person_fingerprint: Mapped[str] = mapped_column(
        String(64),
        nullable=False
    )

    status: Mapped[str] = mapped_column(
        String(20),
        default="pending",
        nullable=False
    )

    provider: Mapped[str] = mapped_column(
        String(100),
        default="ninja",
        nullable=False
    )

    provider_reference: Mapped[str | None] = mapped_column(
        String(255),
        nullable=True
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

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False
    )
