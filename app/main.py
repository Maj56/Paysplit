
from fastapi import FastAPI

from app.routers.auth import router as auth_router
from app.routers.wallets import router as wallets_router
from app.routers.beneficiary import router as beneficiaries_router
from app.routers.banks import router as banks_router
from app.routers.split_rules import router as split_rules_router
from app.routers.kyc import router as kyc_router
from app.routers.payments import router as payments_router


app = FastAPI(
    title="PaySplit API",
    description="Backend API for automated income distribution",
    version="1.0.0"
)

# Authentication
app.include_router(auth_router)

# Identity verification
app.include_router(kyc_router)

# Financial services
app.include_router(wallets_router)
app.include_router(beneficiaries_router)
app.include_router(banks_router)
app.include_router(split_rules_router)
app.include_router(payments_router)


@app.get("/")
def root():
    return {"message": "Welcome to PaySplit API"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
