
import hashlib
from decimal import Decimal
from urllib.parse import quote

import httpx

from app.core.config import (
    FLUTTERWAVE_SECRET_KEY,
    FLUTTERWAVE_BASE_URL,
    FLUTTERWAVE_ENVIRONMENT,
)


class FlutterwaveError(Exception):
    pass


class FlutterwaveService:

    def __init__(self):

        if not FLUTTERWAVE_SECRET_KEY:
            raise FlutterwaveError(
                "Flutterwave secret key is not configured."
            )

        self.secret_key = FLUTTERWAVE_SECRET_KEY
        self.base_url = FLUTTERWAVE_BASE_URL.rstrip("/")

    def _headers(self):
        return {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

    @staticmethod
    def _parse_response(response):
        try:
            return response.json()
        except ValueError as exc:
            raise FlutterwaveError(
                "Flutterwave returned an invalid response."
            ) from exc

    @staticmethod

    def _extract_account(
        result: dict,
        account_name: str | None = None
    ) -> dict:

        if not isinstance(result, dict):
            raise FlutterwaveError(
                "Flutterwave returned an unexpected response."
            )

        if result.get("status") != "success":
            raise FlutterwaveError(
                result.get(
                    "message",
                    "Flutterwave account operation failed."
                )
            )

        data = result.get("data")

        if not isinstance(data, dict):
            raise FlutterwaveError(
                "Flutterwave response is missing account details."
            )

        if str(data.get("response_code")) != "02":
            raise FlutterwaveError(
                "Flutterwave has not confirmed that the account is ready."
            )

        account_number = data.get("account_number")
        bank_name = data.get("bank_name")
        order_ref = data.get("order_ref")

        if not account_number or not bank_name or not order_ref:
            raise FlutterwaveError(
                "Flutterwave did not return complete account details."
            )

        return {
            "account_number": str(account_number),
            "bank_name": bank_name,
            "account_name": account_name,
            "provider_reference": order_ref,
            "provider_customer_id": None,
            "currency": "NGN"
        }


    async def create_permanent_account(
        self,
        email: str,
        first_name: str,
        last_name: str,
        phone_number: str,
        identity_type: str,
        identity_number: str,
        tx_ref: str
    ):

        if identity_type not in ("bvn", "nin"):
            raise FlutterwaveError(
                "Identity type must be BVN or NIN."
            )

        if (
            len(identity_number) != 11
            or not identity_number.isdigit()
        ):
            raise FlutterwaveError(
                "Identity number must contain 11 digits."
            )

        if not tx_ref or len(tx_ref) > 255:
            raise FlutterwaveError(
                "A valid transaction reference is required."
            )

        if not email or not first_name or not last_name:
            raise FlutterwaveError(
                "Customer details are incomplete."
            )

        if not phone_number:
            raise FlutterwaveError(
                "Customer phone number is required."
            )

        customer_name = (
            f"{first_name.strip()} {last_name.strip()}"
        )

        payload = {
            "email": email,
            "currency": "NGN",
            "firstname": first_name,
            "lastname": last_name,
            "phonenumber": phone_number,
            "is_permanent": True,
            "tx_ref": tx_ref,
            "narration": customer_name,
            identity_type: identity_number
        }

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/virtual-account-numbers",
                    headers=self._headers(),
                    json=payload
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave rejected the virtual account request. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave."
            ) from exc

        result = self._parse_response(response)

        return self._extract_account(
            result,
            account_name=customer_name
        )
    async def get_virtual_account(
        self,
        order_ref: str
    ) -> dict:

        if not order_ref or len(order_ref) > 255:
            raise FlutterwaveError(
                "A valid account reference is required."
            )

        encoded_reference = quote(order_ref, safe="")

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    (
                        f"{self.base_url}/virtual-account-numbers/"
                        f"{encoded_reference}"
                    ),
                    headers=self._headers()
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave could not retrieve the virtual account. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave."
            ) from exc

        result = self._parse_response(response)

        return self._extract_account(result)

    async def verify_transaction(
        self,
        transaction_id: int
    ) -> dict:

        if (
            isinstance(transaction_id, bool)
            or not isinstance(transaction_id, int)
            or transaction_id <= 0
        ):
            raise FlutterwaveError(
                "A valid Flutterwave transaction ID is required."
            )

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    (
                        f"{self.base_url}/transactions/"
                        f"{transaction_id}/verify"
                    ),
                    headers=self._headers()
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave could not verify the transaction. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave for transaction verification."
            ) from exc

        result = self._parse_response(response)

        if (
            not isinstance(result, dict)
            or result.get("status") != "success"
        ):
            raise FlutterwaveError(
                result.get(
                    "message",
                    "Flutterwave transaction verification failed."
                )
                if isinstance(result, dict)
                else "Flutterwave returned an unexpected response."
            )

        data = result.get("data")

        if not isinstance(data, dict):
            raise FlutterwaveError(
                "Flutterwave returned incomplete transaction details."
            )

        if data.get("id") != transaction_id:
            raise FlutterwaveError(
                "Flutterwave returned a mismatched transaction ID."
            )

        return data


    
    async def create_bank_transfer_charge(
        self,
        amount: int,
        email: str,
        tx_ref: str,
        fullname: str | None = None,
        phone_number: str | None = None
    ) -> dict:

        if (
            isinstance(amount, bool)
            or not isinstance(amount, int)
            or amount <= 0
        ):
            raise FlutterwaveError(
                "Bank transfer amount must be greater than zero."
            )

        if not email or not tx_ref:
            raise FlutterwaveError(
                "Customer email and transaction reference are required."
            )

        payload = {
            "amount": amount,
            "email": email,
            "currency": "NGN",
            "tx_ref": tx_ref,
            "is_permanent": False,
            "narration": "PaySplit deposit"
        }

        if fullname:
            payload["fullname"] = fullname

        if phone_number:
            payload["phone_number"] = phone_number

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/charges?type=bank_transfer",
                    headers=self._headers(),
                    json=payload
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave rejected the bank transfer request. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave."
            ) from exc

        result = self._parse_response(response)

        if (
            not isinstance(result, dict)
            or result.get("status") != "success"
        ):
            raise FlutterwaveError(
                "Flutterwave could not create the bank transfer."
            )

        meta = result.get("meta")

        authorization = (
            meta.get("authorization")
            if isinstance(meta, dict)
            else None
        )

        if (
            not isinstance(authorization, dict)
            or not authorization.get("transfer_account")
            or not authorization.get("transfer_bank")
        ):
            raise FlutterwaveError(
                "Flutterwave did not return valid bank account details."
            )

        return result


    @staticmethod
    def build_transfer_reference(idempotency_key: str) -> str:
        if not idempotency_key:
            raise FlutterwaveError(
                "A valid internal transaction reference is required."
            )

        digest = hashlib.sha256(
            idempotency_key.encode("utf-8")
        ).hexdigest()[:32]

        reference = f"ps{digest}"

        if FLUTTERWAVE_ENVIRONMENT == "sandbox":
            reference += "_PMCK"

        return reference


    async def initiate_bank_transfer(
        self,
        bank_code: str,
        account_number: str,
        amount: Decimal,
        reference: str,
        beneficiary_name: str,
        narration: str = "PaySplit allocation"
    ) -> dict:

        if not bank_code or not account_number:
            raise FlutterwaveError(
                "Beneficiary bank details are incomplete."
            )

        if not beneficiary_name:
            raise FlutterwaveError(
                "Beneficiary name is required."
            )

        if not reference or len(reference) > 64:
            raise FlutterwaveError(
                "A valid transfer reference is required."
            )

        try:
            transfer_amount = Decimal(str(amount))
        except Exception as exc:
            raise FlutterwaveError(
                "Invalid transfer amount."
            ) from exc

        if not transfer_amount.is_finite() or transfer_amount <= 0:
            raise FlutterwaveError(
                "Transfer amount must be greater than zero."
            )

        if transfer_amount != transfer_amount.to_integral_value():
            raise FlutterwaveError(
                "Flutterwave NGN transfers require whole-naira amounts."
            )

        payload = {
            "account_bank": str(bank_code),
            "account_number": str(account_number),
            "amount": int(transfer_amount),
            "currency": "NGN",
            "reference": reference,
            "beneficiary_name": beneficiary_name,
            "narration": narration
        }

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.post(
                    f"{self.base_url}/transfers",
                    headers=self._headers(),
                    json=payload
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            provider_message = None

            try:
                error_data = exc.response.json()

                if isinstance(error_data, dict):
                    message = error_data.get("message")

                    if isinstance(message, str):
                        provider_message = message[:250]

            except ValueError:
                pass

            error_message = (
                "Flutterwave rejected the transfer request. "
                f"HTTP status: {exc.response.status_code}."
            )

            if provider_message:
                error_message += f" Provider message: {provider_message}"

            raise FlutterwaveError(error_message) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave. "
                "Transfer outcome may be uncertain; verify the reference "
                "before attempting another transfer."
            ) from exc

        result = self._parse_response(response)

        if not isinstance(result, dict) or result.get("status") != "success":
            raise FlutterwaveError(
                result.get(
                    "message",
                    "Flutterwave could not initiate the transfer."
                )
                if isinstance(result, dict)
                else "Flutterwave returned an unexpected response."
            )

        data = result.get("data")

        if not isinstance(data, dict) or not data.get("id"):
            raise FlutterwaveError(
                "Flutterwave did not return a transfer ID."
            )

        return data



    async def get_transfer_by_reference(
        self,
        reference: str
    ) -> dict | None:

        if not reference or len(reference) > 64:
            raise FlutterwaveError(
                "A valid transfer reference is required."
            )

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/transfers",
                    headers=self._headers(),
                    params={
                        "reference": reference,
                        "page": "1",
                        "page_size": "10"
                    }
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave could not search for the transfer. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave while searching "
                "for the transfer."
            ) from exc

        result = self._parse_response(response)

        if (
            not isinstance(result, dict)
            or result.get("status") != "success"
        ):
            raise FlutterwaveError(
                result.get(
                    "message",
                    "Flutterwave transfer lookup failed."
                )
                if isinstance(result, dict)
                else "Flutterwave returned an unexpected response."
            )

        transfers = result.get("data")

        if not isinstance(transfers, list):
            raise FlutterwaveError(
                "Flutterwave returned an invalid transfer list."
            )

        for transfer in transfers:
            if (
                isinstance(transfer, dict)
                and transfer.get("reference") == reference
            ):
                return transfer

        return None





    async def get_transfer(
        self,
        transfer_id: int
    ) -> dict:

        if (
            isinstance(transfer_id, bool)
            or not isinstance(transfer_id, int)
            or transfer_id <= 0
        ):
            raise FlutterwaveError(
                "A valid Flutterwave transfer ID is required."
            )

        try:
            async with httpx.AsyncClient(timeout=30) as client:
                response = await client.get(
                    f"{self.base_url}/transfers/{transfer_id}",
                    headers=self._headers()
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            raise FlutterwaveError(
                "Flutterwave could not retrieve the transfer. "
                f"HTTP status: {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:
            raise FlutterwaveError(
                "Unable to connect to Flutterwave."
            ) from exc

        result = self._parse_response(response)

        if not isinstance(result, dict) or result.get("status") != "success":
            raise FlutterwaveError(
                result.get(
                    "message",
                    "Unable to retrieve transfer status."
                )
                if isinstance(result, dict)
                else "Flutterwave returned an unexpected response."
            )

        data = result.get("data")

        if not isinstance(data, dict):
            raise FlutterwaveError(
                "Flutterwave returned incomplete transfer details."
            )

        return data
