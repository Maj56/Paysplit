
import os

from dotenv import load_dotenv

load_dotenv()


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value or not value.strip():
        raise RuntimeError(
            f"{name} is not configured."
        )

    return value.strip()


# Application security
SECRET_KEY = get_required_env("SECRET_KEY")

ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30


# Email verification - Brevo
BREVO_API_KEY = os.getenv("BREVO_API_KEY")
BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL")
BREVO_SENDER_NAME = os.getenv(
    "BREVO_SENDER_NAME",
    "PaySplit"
)
BREVO_BASE_URL = "https://api.brevo.com/v3"


# Identity verification - Ninja
NINJA_PUBLIC_KEY = os.getenv("NINJA_PUBLIC_KEY")
NINJA_SECRET_KEY = os.getenv("NINJA_SECRET_KEY")

NINJA_BASE_URL = os.getenv(
    "NINJA_BASE_URL",
    "https://api.sandbox.ninja.boucloud.io"
).rstrip("/")


# Virtual accounts and payments - Flutterwave
FLUTTERWAVE_SECRET_KEY = os.getenv(
    "FLUTTERWAVE_SECRET_KEY"
)

FLUTTERWAVE_BASE_URL = os.getenv(
    "FLUTTERWAVE_BASE_URL",
    "https://api.flutterwave.com/v3"
).rstrip("/")

# Flutterwave webhook security
FLUTTERWAVE_WEBHOOK_SECRET_HASH = os.getenv(
    "FLUTTERWAVE_WEBHOOK_SECRET_HASH"
)
