
import os

from dotenv import load_dotenv


# Load local environment variables.
# Render supplies its own environment variables.
load_dotenv()


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value or not value.strip():
        raise RuntimeError(
            f"{name} is not configured."
        )

    return value.strip()


# Application environment
APP_ENVIRONMENT = os.getenv(
    "APP_ENVIRONMENT",
    "development"
).strip().lower()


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
NINJA_ENVIRONMENT = os.getenv(
    "NINJA_ENVIRONMENT",
    "sandbox"
).strip().lower()

if NINJA_ENVIRONMENT not in ("sandbox", "production"):
    raise RuntimeError(
        "NINJA_ENVIRONMENT must be sandbox or production."
    )

NINJA_PUBLIC_KEY = get_required_env("NINJA_PUBLIC_KEY")
NINJA_SECRET_KEY = get_required_env("NINJA_SECRET_KEY")

NINJA_BASE_URL = get_required_env(
    "NINJA_BASE_URL"
).rstrip("/")


# Flutterwave - SANDBOX ONLY
FLUTTERWAVE_ENVIRONMENT = "sandbox"

FLUTTERWAVE_SECRET_KEY = get_required_env(
    "FLUTTERWAVE_SECRET_KEY"
)

if not FLUTTERWAVE_SECRET_KEY.startswith("FLWSECK_TEST-"):
    raise RuntimeError(
        "PaySplit is configured for Flutterwave Sandbox only. "
        "A Flutterwave Test Secret Key is required."
    )

# Flutterwave uses the same API host for Test and Live.
# The Test Secret Key determines the Sandbox environment.
FLUTTERWAVE_BASE_URL = "https://api.flutterwave.com/v3"


# Flutterwave Sandbox webhook security
FLUTTERWAVE_WEBHOOK_SECRET_HASH = get_required_env(
    "FLUTTERWAVE_WEBHOOK_SECRET_HASH"
)
