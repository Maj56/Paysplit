
# import os

# from dotenv import load_dotenv

# load_dotenv()


# def get_required_env(name: str) -> str:
#     value = os.getenv(name)

#     if not value or not value.strip():
#         raise RuntimeError(
#             f"{name} is not configured."
#         )

#     return value.strip()


# # Application security
# SECRET_KEY = get_required_env("SECRET_KEY")

# ALGORITHM = "HS256"
# ACCESS_TOKEN_EXPIRE_MINUTES = 30


# # Email verification - Brevo
# BREVO_API_KEY = os.getenv("BREVO_API_KEY")
# BREVO_SENDER_EMAIL = os.getenv("BREVO_SENDER_EMAIL")
# BREVO_SENDER_NAME = os.getenv(
#     "BREVO_SENDER_NAME",
#     "PaySplit"
# )
# BREVO_BASE_URL = "https://api.brevo.com/v3"


# # Identity verification - Ninja

# NINJA_ENVIRONMENT = os.getenv(
#     "NINJA_ENVIRONMENT",
#     "sandbox"
# ).strip().lower()

# if NINJA_ENVIRONMENT == "production":
#     load_dotenv(".env.production", override=True)

# elif NINJA_ENVIRONMENT != "sandbox":
#     raise RuntimeError(
#         "NINJA_ENVIRONMENT must be sandbox or production."
#     )

# NINJA_PUBLIC_KEY = get_required_env("NINJA_PUBLIC_KEY")
# NINJA_SECRET_KEY = get_required_env("NINJA_SECRET_KEY")

# NINJA_BASE_URL = get_required_env("NINJA_BASE_URL").rstrip("/")


# # Virtual accounts and payments - Flutterwave
# FLUTTERWAVE_SECRET_KEY = os.getenv(
#     "FLUTTERWAVE_SECRET_KEY"
# )

# FLUTTERWAVE_BASE_URL = os.getenv(
#     "FLUTTERWAVE_BASE_URL",
#     "https://api.flutterwave.com/v3"
# ).rstrip("/")

# # Flutterwave webhook security
# FLUTTERWAVE_WEBHOOK_SECRET_HASH = os.getenv(
#     "FLUTTERWAVE_WEBHOOK_SECRET_HASH"
# )



import os

from dotenv import load_dotenv


# Load local environment variables.
# On Render, environment variables are supplied by Render.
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


# Payments and virtual accounts - Flutterwave
FLUTTERWAVE_SECRET_KEY = get_required_env(
    "FLUTTERWAVE_SECRET_KEY"
)

FLUTTERWAVE_BASE_URL = os.getenv(
    "FLUTTERWAVE_BASE_URL",
    "https://api.flutterwave.com/v3"
).rstrip("/")

FLUTTERWAVE_WEBHOOK_SECRET_HASH = get_required_env(
    "FLUTTERWAVE_WEBHOOK_SECRET_HASH"
)


# PaySplit payment environment
FLUTTERWAVE_ENVIRONMENT = os.getenv(
    "FLUTTERWAVE_ENVIRONMENT",
    "sandbox"
).strip().lower()

if FLUTTERWAVE_ENVIRONMENT not in ("sandbox", "live"):
    raise RuntimeError(
        "FLUTTERWAVE_ENVIRONMENT must be sandbox or live."
    )

if (
    FLUTTERWAVE_ENVIRONMENT == "sandbox"
    and not FLUTTERWAVE_SECRET_KEY.startswith("FLWSECK_TEST-")
):
    raise RuntimeError(
        "Flutterwave Sandbox requires a Test Secret Key."
    )

if (
    FLUTTERWAVE_ENVIRONMENT == "live"
    and not FLUTTERWAVE_SECRET_KEY.startswith("FLWSECK-")
):
    raise RuntimeError(
        "Flutterwave Live requires a Live Secret Key."
    )


