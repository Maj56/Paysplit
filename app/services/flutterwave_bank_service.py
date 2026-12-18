
import re
import time

import httpx

from app.core.config import (
    FLUTTERWAVE_BASE_URL,
    FLUTTERWAVE_SECRET_KEY,
)


_BANK_CACHE = None
_BANK_CACHE_EXPIRES_AT = 0
_BANK_CACHE_TTL_SECONDS = 3600


class FlutterwaveBankError(Exception):
    """Raised when Flutterwave bank lookup fails."""


def normalize_bank_name(name: str) -> str:
    """
    Normalize bank names so equivalent names
    from different providers can be compared.
    """

    words = re.findall(r"[a-z0-9]+", name.lower())

    ignored_words = {
        "of",
        "nigeria",
        "limited",
        "ltd",
        "plc",
        "digital",
        "services",
    }

    return " ".join(
        word for word in words
        if word not in ignored_words
    )


async def get_flutterwave_bank_directory() -> list[dict]:
    """
    Retrieve Nigerian banks supported by Flutterwave.
    Cache the result for one hour.
    """

    global _BANK_CACHE
    global _BANK_CACHE_EXPIRES_AT

    now = time.time()

    if (
        _BANK_CACHE is not None
        and now < _BANK_CACHE_EXPIRES_AT
    ):
        return _BANK_CACHE

    if not FLUTTERWAVE_SECRET_KEY:
        raise FlutterwaveBankError(
            "Flutterwave secret key is not configured"
        )

    url = f"{FLUTTERWAVE_BASE_URL}/banks/NG"

    headers = {
        "Authorization": f"Bearer {FLUTTERWAVE_SECRET_KEY}",
        "Content-Type": "application/json",
    }

    try:
        async with httpx.AsyncClient(timeout=20) as client:
            response = await client.get(
                url,
                headers=headers,
            )

            response.raise_for_status()

            result = response.json()

    except httpx.HTTPStatusError as error:
        raise FlutterwaveBankError(
            f"Flutterwave bank directory returned HTTP "
            f"{error.response.status_code}"
        ) from error

    except httpx.RequestError as error:
        raise FlutterwaveBankError(
            "Unable to connect to Flutterwave bank directory"
        ) from error

    except ValueError as error:
        raise FlutterwaveBankError(
            "Flutterwave returned an invalid bank directory response"
        ) from error

    banks = result.get("data")

    if not isinstance(banks, list):
        raise FlutterwaveBankError(
            "Flutterwave bank directory has an unexpected format"
        )

    valid_banks = [
        bank for bank in banks
        if isinstance(bank, dict)
        and bank.get("name")
        and bank.get("code")
    ]

    if not valid_banks:
        raise FlutterwaveBankError(
            "Flutterwave returned no valid Nigerian banks"
        )

    _BANK_CACHE = valid_banks
    _BANK_CACHE_EXPIRES_AT = (
        now + _BANK_CACHE_TTL_SECONDS
    )

    return _BANK_CACHE


async def find_flutterwave_bank_code(
    bank_name: str,
) -> str:
    """
    Find the Flutterwave bank code corresponding
    to a verified bank name.
    """

    banks = await get_flutterwave_bank_directory()

    requested_name = normalize_bank_name(bank_name)

    if not requested_name:
        raise FlutterwaveBankError(
            "Bank name is required for Flutterwave lookup"
        )

    matches = [
        bank for bank in banks
        if normalize_bank_name(bank["name"]) == requested_name
    ]

    if len(matches) == 1:
        return str(matches[0]["code"])

    if len(matches) > 1:
        raise FlutterwaveBankError(
            f"Multiple Flutterwave banks match {bank_name}"
        )

    raise FlutterwaveBankError(
        f"No matching Flutterwave bank found for {bank_name}"
    )
