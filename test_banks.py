
import asyncio

from app.services.bank_service import get_bank_directory


async def main():
    banks = await get_bank_directory()

    print("\nSearching for test bank code 001...")

    matches = [
        bank for bank in banks
        if str(bank.get("code")) == "001"
    ]

    if matches:
        for bank in matches:
            print("Bank name:", bank["name"])
            print("Bank code:", bank["code"])
    else:
        print("Test bank code 001 was not found.")


asyncio.run(main())
