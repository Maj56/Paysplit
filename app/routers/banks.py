
from fastapi import APIRouter, HTTPException, Query

from app.services.bank_service import (
    get_bank_directory,
    PaystackAPIError
)


router = APIRouter(
    prefix="/api/v1/banks",
    tags=["Banks"]
)


@router.get("")
async def list_banks(
    search: str | None = Query(default=None)
):
    """
    Retrieve supported banks and optionally search by bank name.
    """

    try:
        banks = await get_bank_directory()

    except PaystackAPIError as error:
        raise HTTPException(
            status_code=502,
            detail=str(error)
        ) from error

    if search:
        search_term = search.strip().casefold()

        banks = [
            bank for bank in banks
            if search_term in bank["name"].casefold()
        ]

    return {
        "banks": [
            {
                "name": bank["name"]
            }
            for bank in banks
        ]
    }
