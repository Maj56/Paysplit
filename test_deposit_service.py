
from decimal import Decimal
import uuid
from unittest.mock import AsyncMock, patch

import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.database import DATABASE_URL, Base
from app.models.beneficiary import Beneficiary
from app.models.dedicated_account import DedicatedAccount
from app.models.deposit import Deposit
from app.models.ledger_account import LedgerAccount
from app.models.split_rules import SplitRule
from app.models.split_run import SplitRun
from app.models.transaction import Transaction
from app.models.user import User
from app.models.wallet import Wallet
from app.services.deposit_service import (
    DepositService,
    DepositServiceError,
)
from app.services.flutterwave_service import FlutterwaveService
from app.services.split_service import SplitService


TEST_ACCOUNT_ID = uuid.UUID(
    "11111111-1111-4111-8111-111111111111"
)

MOCK_VERIFIED_TRANSACTION = {
    "status": "successful",
    "tx_ref": f"paysplit_{TEST_ACCOUNT_ID.hex}",
    "currency": "NGN",
    "payment_type": "bank_transfer",
    "amount": 500000.00,
    "flw_ref": "MOCK_FLW_REFERENCE_001",
}


# --------------------------------------------------
# TEST DATABASE
# --------------------------------------------------

TEST_DATABASE_URL = make_url(DATABASE_URL).set(
    database="paysplit_test_db"
)

if TEST_DATABASE_URL.database != "paysplit_test_db":
    raise RuntimeError("Unsafe test database configuration.")

test_engine = create_engine(
    TEST_DATABASE_URL,
    pool_pre_ping=True,
)

Base.metadata.create_all(bind=test_engine)


def test_uses_isolated_database():
    with test_engine.connect() as connection:
        database_name = connection.execute(
            text("SELECT current_database()")
        ).scalar_one()

    assert database_name == "paysplit_test_db"


@pytest.fixture
def db_session():
    connection = test_engine.connect()
    outer_transaction = connection.begin()

    session = Session(
        bind=connection,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        outer_transaction.rollback()
        connection.close()


# --------------------------------------------------
# DEPOSIT VALIDATION TESTS
# --------------------------------------------------

@pytest.mark.asyncio
async def test_rejects_unsuccessful_payment():

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = {
            **MOCK_VERIFIED_TRANSACTION,
            "status": "failed",
        }

        with pytest.raises(
            DepositServiceError,
            match="not confirmed",
        ):
            await DepositService().process_payment(
                db=None,
                transaction_id=123456,
                webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
            )

        mock_verify.assert_awaited_once_with(123456)


@pytest.mark.asyncio
async def test_rejects_transaction_reference_mismatch():

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = {
            **MOCK_VERIFIED_TRANSACTION,
            "tx_ref": "paysplit_22222222222242228222222222222222",
        }

        with pytest.raises(
            DepositServiceError,
            match="does not match",
        ):
            await DepositService().process_payment(
                db=None,
                transaction_id=123456,
                webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
            )


@pytest.mark.asyncio
async def test_rejects_unsupported_currency():

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = {
            **MOCK_VERIFIED_TRANSACTION,
            "currency": "USD",
        }

        with pytest.raises(
            DepositServiceError,
            match="Only NGN deposits",
        ):
            await DepositService().process_payment(
                db=None,
                transaction_id=123456,
                webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
            )


@pytest.mark.asyncio
async def test_rejects_unsupported_payment_method():

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = {
            **MOCK_VERIFIED_TRANSACTION,
            "payment_type": "card",
        }

        with pytest.raises(
            DepositServiceError,
            match="payment method is not supported",
        ):
            await DepositService().process_payment(
                db=None,
                transaction_id=123456,
                webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
            )


@pytest.mark.asyncio
async def test_rejects_zero_deposit():

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = {
            **MOCK_VERIFIED_TRANSACTION,
            "amount": 0,
        }

        with pytest.raises(
            DepositServiceError,
            match="Invalid deposit amount",
        ):
            await DepositService().process_payment(
                db=None,
                transaction_id=123456,
                webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
            )


# --------------------------------------------------
# SUCCESSFUL DEPOSIT TEST
# --------------------------------------------------

@pytest.mark.asyncio
async def test_successful_deposit_credits_wallet(db_session):
    user = User(
        email="deposit_test@example.com",
        password_hash="test_password_hash",
        full_name="Deposit Test User",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=0,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)

    account = DedicatedAccount(
        id=TEST_ACCOUNT_ID,
        user_id=user.id,
        provider="flutterwave",
        account_number="0000000001",
        currency="NGN",
        status="active",
    )
    db_session.add(account)
    db_session.flush()

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = MOCK_VERIFIED_TRANSACTION

        result = await DepositService().process_payment(
            db=db_session,
            transaction_id=123456,
            webhook_tx_ref=MOCK_VERIFIED_TRANSACTION["tx_ref"],
        )

    db_session.refresh(wallet)

    assert result["status"] == "successful"
    assert result["amount"] == "500000.0"
    assert wallet.balance == 500000

    deposit = db_session.scalar(
        select(Deposit).where(
            Deposit.provider_transaction_id == "123456"
        )
    )

    assert deposit is not None
    assert deposit.status == "successful"
    assert deposit.amount == 500000

    wallet_ledger = db_session.scalar(
        select(LedgerAccount).where(
            LedgerAccount.wallet_id == wallet.id
        )
    )

    assert wallet_ledger is not None
    assert wallet_ledger.balance_kobo == 50000000

    mock_verify.assert_awaited_once_with(123456)


# --------------------------------------------------
# DUPLICATE DEPOSIT TEST
# --------------------------------------------------

@pytest.mark.asyncio
async def test_duplicate_deposit_does_not_credit_wallet_twice(db_session):
    user = User(
        email="duplicate_test@example.com",
        password_hash="test_password_hash",
        full_name="Duplicate Test User",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=0,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)

    account = DedicatedAccount(
        id=TEST_ACCOUNT_ID,
        user_id=user.id,
        provider="flutterwave",
        account_number="0000000002",
        currency="NGN",
        status="active",
    )
    db_session.add(account)
    db_session.flush()

    with patch(
        "app.services.deposit_service.FlutterwaveService.verify_transaction",
        new_callable=AsyncMock,
    ) as mock_verify:

        mock_verify.return_value = MOCK_VERIFIED_TRANSACTION

        service = DepositService()

        first_result = await service.process_payment(
            db_session,
            123456,
            MOCK_VERIFIED_TRANSACTION["tx_ref"],
        )

        second_result = await service.process_payment(
            db_session,
            123456,
            MOCK_VERIFIED_TRANSACTION["tx_ref"],
        )

    db_session.refresh(wallet)

    assert first_result["status"] == "successful"
    assert second_result["status"] == "duplicate"
    assert wallet.balance == 500000

    assert mock_verify.await_count == 2


# --------------------------------------------------
# SPLIT RULE TESTS
# --------------------------------------------------

@pytest.mark.asyncio
async def test_percentage_rule_keeps_allocation_in_main_wallet(db_session):
    user = User(
        email="split_percentage_test@example.com",
        password_hash="test_password_hash",
        full_name="Split Percentage Test",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=5000,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)
    db_session.flush()

    rule = SplitRule(
        user_id=user.id,
        name="Keep 50 percent",
        allocation_type="percentage",
        amount=Decimal("50"),
        wallet_id=wallet.id,
        beneficiary_id=None,
        priority=1,
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    result = await SplitService().execute_split(
        db=db_session,
        user_id=user.id,
        source_reference="split_percentage_test_001",
        total_amount=Decimal("5000.00"),
    )

    db_session.refresh(wallet)

    assert result["status"] == "completed"
    assert result["successful_transfers"] == 0
    assert result["pending_transfers"] == 0
    assert result["failed_transfers"] == 0

    assert wallet.balance == Decimal("5000.00")
    assert wallet.reserved_balance == Decimal("0.00")

    split_run = db_session.scalar(
        select(SplitRun).where(
            SplitRun.source_reference == "split_percentage_test_001"
        )
    )

    assert split_run is not None
    assert split_run.status == "completed"


@pytest.mark.asyncio
async def test_fixed_rule_keeps_allocation_in_main_wallet(db_session):
    user = User(
        email="split_fixed_test@example.com",
        password_hash="test_password_hash",
        full_name="Split Fixed Test",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=5000,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)
    db_session.flush()

    rule = SplitRule(
        user_id=user.id,
        name="Keep fixed amount",
        allocation_type="fixed",
        amount=Decimal("2000"),
        wallet_id=wallet.id,
        beneficiary_id=None,
        priority=1,
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    result = await SplitService().execute_split(
        db=db_session,
        user_id=user.id,
        source_reference="split_fixed_test_001",
        total_amount=Decimal("5000.00"),
    )

    db_session.refresh(wallet)

    assert result["status"] == "completed"
    assert result["successful_transfers"] == 0
    assert result["pending_transfers"] == 0
    assert result["failed_transfers"] == 0

    assert wallet.balance == Decimal("5000.00")
    assert wallet.reserved_balance == Decimal("0.00")


@pytest.mark.asyncio
async def test_rejects_split_allocation_exceeding_deposit(db_session):
    user = User(
        email="split_exceed_test@example.com",
        password_hash="test_password_hash",
        full_name="Split Exceed Test",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=5000,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)
    db_session.flush()

    rule = SplitRule(
        user_id=user.id,
        name="Excessive allocation",
        allocation_type="fixed",
        amount=Decimal("6000"),
        wallet_id=wallet.id,
        beneficiary_id=None,
        priority=1,
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    with pytest.raises(Exception):
        await SplitService().execute_split(
            db=db_session,
            user_id=user.id,
            source_reference="split_exceed_test_001",
            total_amount=Decimal("5000.00"),
        )


# --------------------------------------------------
# SHARED BENEFICIARY TEST DATA
# --------------------------------------------------

def create_beneficiary_test_accounts(db_session, user, wallet):
    beneficiary = Beneficiary(
        user_id=user.id,
        name="Test Beneficiary",
        bank_name="Test Bank",
        account_number="0000000000",
        account_name="Test Account Holder",
        bank_code="000",
    )
    db_session.add(beneficiary)
    db_session.flush()

    wallet_ledger = LedgerAccount(
        user_id=user.id,
        wallet_id=wallet.id,
        name="Main Wallet Ledger",
        account_type="wallet",
        normal_balance="credit",
        balance_kobo=50000000,
        currency="NGN",
    )

    clearing_ledger = LedgerAccount(
        user_id=None,
        wallet_id=None,
        name="Flutterwave Collection Clearing",
        account_type="clearing",
        normal_balance="credit",
        balance_kobo=0,
        currency="NGN",
    )

    db_session.add_all([
        wallet_ledger,
        clearing_ledger,
    ])
    db_session.flush()

    return beneficiary, wallet_ledger, clearing_ledger


# --------------------------------------------------
# SUCCESSFUL BENEFICIARY PAYOUT TEST
# --------------------------------------------------

@pytest.mark.asyncio
async def test_successful_beneficiary_split_payout(db_session):
    user = User(
        email="beneficiary_split_test@example.com",
        password_hash="test_password_hash",
        full_name="Beneficiary Split Test",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=500000,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)
    db_session.flush()

    beneficiary, wallet_ledger, clearing_account = (
        create_beneficiary_test_accounts(db_session, user, wallet)
    )

    rule = SplitRule(
        user_id=user.id,
        name="Beneficiary payout",
        allocation_type="fixed",
        amount=Decimal("2000"),
        wallet_id=None,
        beneficiary_id=beneficiary.id,
        priority=1,
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    flutterwave_response = {
        "data": {
            "id": 123456,
            "status": "SUCCESSFUL",
        }
    }

    with patch.object(
        FlutterwaveService,
        "initiate_bank_transfer",
        new_callable=AsyncMock,
        return_value=flutterwave_response,
    ) as mock_initiate, patch.object(
        FlutterwaveService,
        "get_transfer",
        new_callable=AsyncMock,
        return_value=flutterwave_response,
    ) as mock_get:

        result = await SplitService().execute_split(
            db=db_session,
            user_id=user.id,
            source_reference="beneficiary_split_test_001",
            total_amount=Decimal("500000.00"),
        )

    db_session.refresh(wallet)
    db_session.refresh(wallet_ledger)
    db_session.refresh(clearing_account)

    transaction = db_session.scalar(
        select(Transaction).where(
            Transaction.idempotency_key.like("split_%")
        )
    )

    assert result["status"] == "completed"
    assert result["successful_transfers"] == 1
    assert result["pending_transfers"] == 0
    assert result["failed_transfers"] == 0

    mock_initiate.assert_awaited_once()
    mock_get.assert_awaited()

    assert transaction is not None
    assert transaction.reservation_status == "settled"
    assert transaction.amount == Decimal("2000")

    assert wallet.balance == Decimal("498000")
    assert wallet.reserved_balance == Decimal("0")

    assert wallet_ledger.balance_kobo == 49800000
    assert clearing_account.balance_kobo == 200000


# --------------------------------------------------
# FAILED BENEFICIARY PAYOUT TEST
# --------------------------------------------------

@pytest.mark.asyncio
async def test_failed_beneficiary_split_payout_releases_reservation(db_session):
    user = User(
        email="failed_split@example.com",
        password_hash="test_password_hash",
        full_name="Failed Split Test",
    )
    db_session.add(user)
    db_session.flush()

    wallet = Wallet(
        user_id=user.id,
        name="Main Wallet",
        balance=500000,
        reserved_balance=0,
        currency="NGN",
        is_main=True,
    )
    db_session.add(wallet)
    db_session.flush()

    beneficiary, wallet_ledger, clearing_ledger = (
        create_beneficiary_test_accounts(db_session, user, wallet)
    )

    rule = SplitRule(
        user_id=user.id,
        name="Failed beneficiary payout",
        allocation_type="fixed",
        amount=Decimal("2000"),
        wallet_id=None,
        beneficiary_id=beneficiary.id,
        priority=1,
        is_active=True,
    )
    db_session.add(rule)
    db_session.flush()

    failed_flutterwave_response = {
        "data": {
            "id": 123457,
            "status": "FAILED",
        }
    }

    with patch.object(
        FlutterwaveService,
        "initiate_bank_transfer",
        new_callable=AsyncMock,
        return_value=failed_flutterwave_response,
    ) as mock_initiate, patch.object(
        FlutterwaveService,
        "get_transfer",
        new_callable=AsyncMock,
        return_value=failed_flutterwave_response,
    ) as mock_get_transfer:

        result = await SplitService().execute_split(
            db=db_session,
            user_id=user.id,
            source_reference="failed_split_test_001",
            total_amount=Decimal("500000.00"),
        )

    db_session.refresh(wallet)
    db_session.refresh(wallet_ledger)
    db_session.refresh(clearing_ledger)

    transaction = db_session.scalar(
        select(Transaction).where(
            Transaction.idempotency_key.like("split_%")
        )
    )

    assert result["failed_transfers"] == 1
    assert result["successful_transfers"] == 0
    assert result["pending_transfers"] == 0

    mock_initiate.assert_awaited_once()
    mock_get_transfer.assert_awaited()

    assert transaction is not None
    assert transaction.reservation_status == "released"

    assert wallet.balance == Decimal("500000")
    assert wallet.reserved_balance == Decimal("0")

    assert wallet_ledger.balance_kobo == 50000000
    assert clearing_ledger.balance_kobo == 0
