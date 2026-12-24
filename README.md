# PaySplit – Backend API

PaySplit is a backend payment-splitting application built with Python and FastAPI. It is designed to allow users to receive funds, manage wallets, configure payment distribution rules, and distribute funds to beneficiaries.

The application integrates with Flutterwave for payment and transfer operations and uses a ledger-based accounting structure to record financial activities.

The project demonstrates backend development concepts including REST API design, authentication, database relationships, financial transaction processing, third-party API integration, and database migrations.

## Project Features

- User registration and login.
- JWT-based authentication.
- Password hashing.
- Email verification using OTP.
- KYC verification management.
- Automatic main NGN wallet creation during registration.
- Additional wallet creation and management.
- Dedicated virtual bank account management.
- Bank lookup and account verification.
- Beneficiary management.
- Configurable payment splitting rules.
- Deposit verification and processing.
- Automated fund distribution.
- Ledger accounts and journal entries.
- Database migrations with Alembic.
- Flutterwave payment integration.
- Email delivery integration.

## Technology Stack

| Technology | Purpose |
|---|---|
| Python | Backend programming language |
| FastAPI | REST API framework |
| PostgreSQL | Relational database |
| SQLAlchemy | Database ORM |
| Alembic | Database migrations |
| Pydantic | Request validation and response schemas |
| JWT | Authentication |
| Flutterwave | Payment and transfer integration |
| Brevo | Email delivery |
| Uvicorn | ASGI application server |
| Ninja | External bank/account lookup integration |

## Complete Project Structure

```text
Paysplit/
│
├── app/
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── config.py
│   │   └── security.py
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   ├── beneficiary.py
│   │   ├── dedicated_account.py
│   │   ├── deposit.py
│   │   ├── email_verification.py
│   │   ├── journal_entry.py
│   │   ├── kyc_record.py
│   │   ├── ledger_account.py
│   │   ├── ledger_entry.py
│   │   ├── split_rules.py
│   │   ├── split_run.py
│   │   ├── transaction.py
│   │   ├── user.py
│   │   └── wallet.py
│   │
│   ├── routers/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── banks.py
│   │   ├── beneficiary.py
│   │   ├── kyc.py
│   │   ├── payments.py
│   │   ├── split_rules.py
│   │   └── wallets.py
│   │
│   ├── schemas/
│   │   ├── __init__.py
│   │   ├── auth.py
│   │   ├── beneficiary.py
│   │   ├── kyc.py
│   │   ├── split_rules.py
│   │   └── wallet.py
│   │
│   ├── services/
│   │   ├── __init__.py
│   │   ├── bank_service.py
│   │   ├── deposit_service.py
│   │   ├── email_service.py
│   │   ├── email_verification_service.py
│   │   ├── flutterwave_service.py
│   │   ├── kyc_service.py
│   │   ├── ledger_service.py
│   │   ├── ninja_service.py
│   │   └── split_service.py
│   │
│   ├── __init__.py
│   ├── database.py
│   ├── dependencies.py
│   └── main.py
│
├── migrations/
│   ├── versions/
│   │   ├── 02df071e47ca_add_main_wallet.py
│   │   ├── 17ce197d067a_add_phone_verification_table.py
│   │   ├── 18a97c3b3817_add_dedicated_accounts.py
│   │   ├── 21b057b8a6ea_remove_phone_verification_fields.py
│   │   ├── 270de5e6037b_add_user_kyc_and_phone_verification_.py
│   │   ├── 39f490a136b4_add_split_run_constraints.py
│   │   ├── 48e03f13e433_create_email_verification_table.py
│   │   ├── 5c5df98d292c_add_kyc_records.py
│   │   ├── 66d5ea166dbd_enforce_lowercase_user_emails.py
│   │   ├── 795b5aa282b0_add_wallet_balance_and_currency_.py
│   │   ├── 80fc85c0fbbf_add_journal_entry_status_constraint.py
│   │   ├── 876b85fde1c3_add_email_verification_status.py
│   │   ├── b4549b5f8de9_add_deposits.py
│   │   ├── c8c103cea4f2_link_ledger_accounts_to_wallets.py
│   │   └── f81d3a165d19_create_initial_paysplit_tables.py
│   │
│   ├── env.py
│   ├── README
│   └── script.py.mako
│
├── .env
├── .gitignore
├── alembic.ini
├── Procfile
├── README.md
├── requirements.txt
└── test_banks.py
```

## Architecture Overview

PaySplit uses a layered backend architecture to separate API endpoints, database models, validation schemas, and business logic.

### 1. Core

Location: `app/core/`

Contains application configuration and security functionality.

- `config.py` – Loads application settings and environment variables.
- `security.py` – Handles security-related operations such as password hashing and authentication token functionality.
- `__init__.py` – Marks the directory as a Python package.

### 2. Models

Location: `app/models/`

Contains SQLAlchemy database models representing the application's data structures.

| File | Responsibility |
|---|---|
| `user.py` | User accounts and authentication-related data |
| `wallet.py` | User wallets, balances, currency, and main wallet designation |
| `ledger_account.py` | Accounting accounts linked to wallets and financial operations |
| `ledger_entry.py` | Individual debit and credit accounting entries |
| `journal_entry.py` | Journal transaction records |
| `deposit.py` | Incoming deposit records |
| `dedicated_account.py` | Dedicated bank account records associated with users |
| `beneficiary.py` | Payment recipients |
| `split_rules.py` | Rules governing fund distribution |
| `split_run.py` | Records of split execution |
| `transaction.py` | Financial transaction records |
| `kyc_record.py` | Know Your Customer verification records |
| `email_verification.py` | Email verification records and OTP information |
| `__init__.py` | Package initialization |

### 3. Routers

Location: `app/routers/`

Contains the REST API endpoints exposed to clients.

| File | Responsibility |
|---|---|
| `auth.py` | Registration, login, email verification, and current-user endpoints |
| `banks.py` | Bank-related API endpoints |
| `beneficiary.py` | Beneficiary management endpoints |
| `kyc.py` | KYC submission and verification endpoints |
| `payments.py` | Payment and deposit-related endpoints |
| `split_rules.py` | Payment splitting rule management |
| `wallets.py` | Wallet creation, listing, and retrieval |
| `__init__.py` | Package initialization |

### 4. Schemas

Location: `app/schemas/`

Contains Pydantic schemas used to validate incoming requests and structure API responses.

| File | Responsibility |
|---|---|
| `auth.py` | Authentication request and response schemas |
| `beneficiary.py` | Beneficiary validation and response schemas |
| `kyc.py` | KYC request and response schemas |
| `split_rules.py` | Split rule validation and response schemas |
| `wallet.py` | Wallet request and response schemas |
| `__init__.py` | Package initialization |

### 5. Services

Location: `app/services/`

Contains the application's business logic and external service integrations.

| File | Responsibility |
|---|---|
| `bank_service.py` | Bank-related business operations |
| `deposit_service.py` | Deposit verification, processing, and ledger posting |
| `email_service.py` | Email delivery |
| `email_verification_service.py` | OTP generation and email verification operations |
| `flutterwave_service.py` | Flutterwave API integration |
| `kyc_service.py` | KYC business logic |
| `ledger_service.py` | Journal posting and debit/credit accounting operations |
| `ninja_service.py` | Integration with the Ninja bank/account service |
| `split_service.py` | Split allocation validation and fund distribution |
| `__init__.py` | Package initialization |

### 6. Database and Application Entry Points

| File | Responsibility |
|---|---|
| `app/database.py` | Database engine, session configuration, and SQLAlchemy base |
| `app/dependencies.py` | Shared FastAPI dependencies, including database sessions and current-user authentication |
| `app/main.py` | FastAPI application initialization and router registration |
| `alembic.ini` | Alembic migration configuration |
| `migrations/env.py` | Alembic database migration environment |
| `migrations/script.py.mako` | Template used to generate migration scripts |
| `migrations/README` | Migration directory documentation |
| `requirements.txt` | Python dependencies |
| `Procfile` | Application startup command for deployment |
| `.gitignore` | Files and directories excluded from Git |
| `.env` | Local environment configuration; must not be committed |
| `test_banks.py` | Bank-related test script |

## How PaySplit Works

### User Registration and Authentication

1. A user registers with the application.
2. The backend validates the registration details.
3. The password is securely hashed.
4. A user record is created.
5. A main NGN wallet and its corresponding ledger account are created.
6. An email verification OTP is sent.
7. The user verifies their email and can subsequently authenticate.

Authentication uses JWT tokens to protect user-specific API resources.

### Wallet Management

Each wallet belongs to a user through its `user_id`.

The application automatically creates one main NGN wallet during registration. Users can also create additional wallets.

A database constraint ensures that each user can have no more than one main wallet.

Wallets are linked to ledger accounts so that financial operations can be recorded separately from the wallet's displayed balance.

### KYC and Dedicated Accounts

Users go through KYC verification before accessing restricted wallet and financial operations.

The application uses dedicated bank account records to associate incoming bank transfers with the correct users.

### Deposits

1. A payment is initiated through the payment integration.
2. The payment provider verifies the transaction.
3. PaySplit checks the transaction reference, amount, currency, and payment status.
4. Duplicate transactions are rejected.
5. The deposit is recorded.
6. A balanced journal entry records the movement between the clearing account and the user's wallet ledger.
7. The wallet balance is updated.
8. The split service can process the user's configured distribution rules.

### Automated Payment Splitting

Users configure rules that determine how received funds should be distributed.

The split service:

1. Retrieves the user's main NGN wallet.
2. Loads the applicable split rules.
3. Calculates the allocation for each beneficiary.
4. Validates the allocation amounts.
5. Initiates eligible transfers through Flutterwave.
6. Records successful financial movements through ledger entries and transaction records.

## Database Design and Accounting

PaySplit uses PostgreSQL with SQLAlchemy for database operations.

Alembic manages schema changes through version-controlled migrations.

The accounting design separates:

- Wallets: user-facing financial balances.
- Ledger accounts: accounting representations of balances.
- Journal entries: grouped accounting transactions.
- Ledger entries: individual debit and credit records.

Journal postings are designed to maintain balanced accounting records.

This approach makes it easier to trace financial movements and maintain a consistent accounting history.

## Getting Started

### Prerequisites

Before running PaySplit, install:

- Python 3.12 or another Python version supported by the project's dependencies.
- PostgreSQL.
- Git.

You will also need credentials for the external services configured in the application.

### 1. Clone the Repository

```bash
git clone https://github.com/Maj56/Paysplit.git
```

### 2. Navigate into the Project

```bash
cd Paysplit
```

### 3. Create a Virtual Environment

```bash
python -m venv venv
```

Activate it on Windows PowerShell:

```powershell
.\venv\Scripts\Activate.ps1
```

### 4. Install Dependencies

```bash
pip install -r requirements.txt
```

### 5. Configure Environment Variables

Create a `.env` file in the project root.

Add the environment variables required by `app/core/config.py`.

Example:

```env
DATABASE_URL=your_postgresql_database_url
SECRET_KEY=your_secret_key

FLUTTERWAVE_SECRET_KEY=your_flutterwave_secret_key
FLUTTERWAVE_BASE_URL=your_flutterwave_base_url
```

Also configure the email and bank-service credentials required by the application.

Replace all placeholders with valid credentials. Never commit real secrets, API keys, or database passwords to GitHub.

### 6. Run Database Migrations

Ensure PostgreSQL is running and your database is accessible.

Apply the migrations:

```bash
alembic upgrade head
```

### 7. Start the Application

```bash
uvicorn app.main:app --reload
```

The API will be available at:

`http://127.0.0.1:8000`

## API Documentation

FastAPI automatically generates interactive API documentation.

Once the application is running:

- Swagger UI: `http://127.0.0.1:8000/docs`
- ReDoc: `http://127.0.0.1:8000/redoc`

These interfaces allow developers to explore endpoints, inspect request and response schemas, and test API operations.
## Deployment

PaySplit is deployed on Render.

The application uses PostgreSQL for persistent storage and Uvicorn
as its ASGI server.

### Render Configuration

Build Command:

pip install -r requirements.txt

Start Command:

alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port $PORT

### Environment Configuration

Configure all required environment variables in Render.

Use sandbox credentials for Flutterwave and the KYC provider.
Never expose API keys, database credentials, or other secrets
in the repository.

### Health Check

The deployed API health endpoint is:

https://paysplit-nm85.onrender.com/health

### API Documentation

- Swagger UI: /docs
- ReDoc: /redoc
- OpenAPI specification: /openapi.json
