
import logging

import httpx

from app.core.config import (
    NINJA_SECRET_KEY,
    NINJA_BASE_URL
)

logger = logging.getLogger(__name__)


class NinjaAPIError(Exception):
    def __init__(
        self,
        message: str,
        status_code: int | None = None
    ):
        super().__init__(message)
        self.status_code = status_code


class NinjaService:

    def __init__(self):
        if not NINJA_SECRET_KEY:
            raise NinjaAPIError(
                "Ninja secret key is not configured."
            )

        self.secret_key = NINJA_SECRET_KEY
        self.base_url = NINJA_BASE_URL.rstrip("/")

    async def verify_identity(
        self,
        identity_type: str,
        identity_number: str,
        first_name: str,
        last_name: str,
        date_of_birth=None
    ) -> dict:

        if identity_type not in ("bvn", "nin"):
            raise ValueError(
                "Identity type must be BVN or NIN."
            )

        payload = {
            "idType": identity_type,
            "mode": "verify",
            "idNumber": identity_number,
            "firstName": first_name,
            "lastName": last_name
        }

        if date_of_birth is not None:
            payload["dateOfBirth"] = (
                date_of_birth.isoformat()
                if hasattr(date_of_birth, "isoformat")
                else str(date_of_birth)
            )

        headers = {
            "Authorization": f"Bearer {self.secret_key}",
            "Content-Type": "application/json",
            "Accept": "application/json"
        }

        try:
            async with httpx.AsyncClient(
                timeout=30
            ) as client:

                response = await client.post(
                    f"{self.base_url}/api/identity/identify",
                    headers=headers,
                    json=payload
                )

                response.raise_for_status()

        except httpx.HTTPStatusError as exc:
            logger.error(
                "Ninja returned HTTP %s: %s",
                exc.response.status_code,
                exc.response.text[:1000]
            )

            raise NinjaAPIError(
                "Ninja identity verification request failed.",
                exc.response.status_code
            ) from exc

        except httpx.RequestError as exc:
            logger.exception(
                "Ninja connection error: %s",
                type(exc).__name__
            )

            raise NinjaAPIError(
                f"Unable to connect to Ninja ({type(exc).__name__})."
            ) from exc

        try:
            result = response.json()

        except ValueError as exc:
            raise NinjaAPIError(
                "Ninja returned an invalid response."
            ) from exc

        if not isinstance(result, dict):
            raise NinjaAPIError(
                "Ninja returned an unexpected response."
            )

        if not isinstance(result.get("found"), bool):
            raise NinjaAPIError(
                "Ninja response is missing the identity result."
            )

        if result["found"] and (
            not isinstance(result.get("verified"), bool)
            or result.get("recommendation") not in (
                "accept",
                "review",
                "reject"
            )
        ):
            raise NinjaAPIError(
                "Ninja returned an incomplete verification result."
            )

        return result
