
import os
import time

import httpx

from dotenv import load_dotenv


load_dotenv()

PAYSTACK_BASE_URL = "https://api.paystack.co"

PAYSTACK_SECRET_KEY = os.getenv("PAYSTACK_SECRET_KEY")

_BANK_CACHE = None

_BANK_CACHE_EXPIRES_AT = 0

_BANK_CACHE_TTL_SECONDS = 3600

class PaystackAPIError(Exception):
    """Raised when communication with Paystack fails."""


def get_headers() -> dict:
    """
    Build the authentication headers required by Paystack.
    """

    if not PAYSTACK_SECRET_KEY:
        raise PaystackAPIError(
            "Paystack secret key is not configured"
        )

    return {
        "Authorization": f"Bearer {PAYSTACK_SECRET_KEY}",
        "Content-Type": "application/json"
    }



async def get_bank_directory() -> list[dict]:
    """
    Retrieve Nigerian banks supported by Paystack.
    Use cached data when it is still valid.
    """

    global _BANK_CACHE, _BANK_CACHE_EXPIRES_AT

    current_time = time.monotonic()

    # Check whether valid cached data exists.
    if (
        _BANK_CACHE is not None
        and current_time < _BANK_CACHE_EXPIRES_AT
    ):
        print("Using cached bank directory...")
        return _BANK_CACHE

    headers = get_headers()

    params = {
        "country": "nigeria",
        "currency": "NGN"
    }

    print("Retrieving fresh bank directory from Paystack...")

    try:
        async with httpx.AsyncClient(
            timeout=30.0,
            trust_env=False
        ) as client:

            response = await client.get(
                f"{PAYSTACK_BASE_URL}/bank",
                headers=headers,
                params=params
            )

            response.raise_for_status()

            result = response.json()

    except httpx.HTTPError as error:
        raise PaystackAPIError(
            "Unable to retrieve banks from Paystack"
        ) from error

    if not result.get("status"):
        raise PaystackAPIError(
            result.get("message", "Bank retrieval failed")
        )

    banks = result.get("data", [])

    active_banks = [
        bank for bank in banks
        if bank.get("active") is True
        and bank.get("is_deleted") is not True
    ]

    # Store the retrieved banks in memory.
    _BANK_CACHE = active_banks

    # Calculate when the cached data should expire.
    _BANK_CACHE_EXPIRES_AT = (
        time.monotonic() + _BANK_CACHE_TTL_SECONDS
    )

    print("Total banks received:", len(banks))
    print("Total active banks:", len(active_banks))

    return active_banks




def normalize_bank_name(name: str) -> str:
    """
    Normalize a bank name for consistent comparison.
    """

    return " ".join(name.lower().strip().split())




async def find_bank_by_name(bank_name: str) -> dict:
    """
    Find a bank using its exact name or an unambiguous
    partial name match.
    """

    banks = await get_bank_directory()

    requested_name = normalize_bank_name(bank_name)

    if not requested_name:
        raise ValueError("Bank name cannot be empty")

    # First, look for an exact match.
    exact_matches = [
        bank for bank in banks
        if normalize_bank_name(bank["name"]) == requested_name
    ]

    if len(exact_matches) == 1:
        return exact_matches[0]

    # If no exact match exists, look for partial matches.
    partial_matches = [
        bank for bank in banks
        if requested_name in normalize_bank_name(bank["name"])
    ]

    if len(partial_matches) == 1:
        return partial_matches[0]

    if len(partial_matches) > 1:
        raise ValueError(
            "Multiple banks match this name. Please provide the full bank name."
        )

    raise ValueError("Bank not found or not supported")


async def resolve_bank_account(
    bank_name: str,
    account_number: str
) -> dict:
    """
    Resolve a bank account using its bank name and account number.
    """

    bank = await find_bank_by_name(bank_name)

    bank_code = bank["code"]

    headers = get_headers()

    params = {
        "account_number": account_number,
        "bank_code": bank_code
    }

    async with httpx.AsyncClient(
    timeout=30.0,
    trust_env=False
    ) as client:

        try:
            response = await client.get(
                f"{PAYSTACK_BASE_URL}/bank/resolve",
                headers=headers,
                params=params
            )

            response.raise_for_status()

        except httpx.HTTPStatusError as error:
            print("Paystack HTTP status:", error.response.status_code)
            print("Paystack response:", error.response.text)

            if error.response.status_code == 429:
                raise PaystackAPIError(
                    "Paystack account-resolution limit exceeded. Try again later."
                ) from error

            raise PaystackAPIError(
                "Paystack rejected the account resolution request"
            ) from error

        except httpx.RequestError as error:
            print("Paystack connection error:", repr(error))

            raise PaystackAPIError(
                "Unable to connect to Paystack"
            ) from error

    result = response.json()
    if not result.get("status"):
        raise ValueError(
            result.get("message", "Account resolution failed")
        )

    account = result["data"]

    return {
        "bank_name": bank["name"],
        "bank_code": bank["code"],
        "account_number": account["account_number"],
        "account_name": account["account_name"]
    }


async def inspect_test_bank():
    banks = await get_bank_directory()

    matches = [
        bank for bank in banks
        if str(bank.get("code")) == "001"
    ]

    print("Test bank code 001:", matches)