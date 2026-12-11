
import logging

import httpx
from pydantic import TypeAdapter, EmailStr, ValidationError

from app.core.config import (
    BREVO_API_KEY,
    BREVO_SENDER_EMAIL,
    BREVO_SENDER_NAME,
    BREVO_BASE_URL
)

logger = logging.getLogger(__name__)

email_validator = TypeAdapter(EmailStr)


class EmailServiceError(Exception):
    pass


class EmailService:

    def __init__(self):

        if not BREVO_API_KEY:
            raise EmailServiceError(
                "Brevo API key is not configured."
            )

        if not BREVO_SENDER_EMAIL:
            raise EmailServiceError(
                "Brevo sender email is not configured."
            )

        try:
            self.sender_email = str(
                email_validator.validate_python(
                    BREVO_SENDER_EMAIL.strip()
                )
            ).lower()

        except ValidationError as exc:
            raise EmailServiceError(
                "Brevo sender email is invalid."
            ) from exc

        self.api_key = BREVO_API_KEY
        self.sender_name = BREVO_SENDER_NAME
        self.base_url = BREVO_BASE_URL.rstrip("/")

    @staticmethod
    def validate_email(email: str) -> str:
        try:
            return str(
                email_validator.validate_python(
                    email.strip()
                )
            ).lower()

        except (ValidationError, AttributeError) as exc:
            raise EmailServiceError(
                "A valid recipient email address is required."
            ) from exc

    async def send_email(
        self,
        recipient,
        subject,
        html_content,
        text_content
    ):

        recipient = self.validate_email(recipient)

        url = f"{self.base_url}/smtp/email"

        headers = {
            "accept": "application/json",
            "api-key": self.api_key,
            "content-type": "application/json"
        }

        payload = {
            "sender": {
                "name": self.sender_name,
                "email": self.sender_email
            },
            "to": [{"email": recipient}],
            "subject": subject,
            "htmlContent": html_content,
            "textContent": text_content
        }

        try:
            async with httpx.AsyncClient(timeout=15) as client:

                response = await client.post(
                    url,
                    headers=headers,
                    json=payload
                )

                response.raise_for_status()

                return response.json()

        except httpx.HTTPStatusError as exc:

            logger.error(
                "Brevo API error. Status: %s. Response: %s",
                exc.response.status_code,
                exc.response.text
            )

            raise EmailServiceError(
                f"Brevo rejected the request. HTTP {exc.response.status_code}"
            ) from exc

        except httpx.RequestError as exc:

            logger.exception(
                "Could not connect to Brevo."
            )

            raise EmailServiceError(
                "Could not connect to Brevo."
            ) from exc

    async def send_otp(self, recipient, otp):

        subject = "Your PaySplit Email Verification Code"

        html_content = f"""
        <html>
            <body>
                <h2>Welcome to PaySplit</h2>
                <p>Your email verification code is:</p>
                <h1>{otp}</h1>
                <p>This code expires in 5 minutes.</p>
                <p>If you did not request this code, ignore this email.</p>
            </body>
        </html>
        """

        text_content = (
            f"Your PaySplit verification code is {otp}. "
            "It expires in 5 minutes."
        )

        return await self.send_email(
            recipient,
            subject,
            html_content,
            text_content
        )
