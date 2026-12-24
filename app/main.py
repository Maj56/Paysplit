
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.routers.auth import router as auth_router
from app.routers.wallets import router as wallets_router
from app.routers.beneficiary import router as beneficiaries_router
from app.routers.banks import router as banks_router
from app.routers.split_rules import router as split_rules_router
from app.routers.kyc import router as kyc_router
from app.routers.payments import router as payments_router
from app.routers.transactions import router as transactions_router
from app.routers.pay_schedule import router as pay_schedule_router
from app.routers import schedule_runner

from app.services.scheduled_split_worker import scheduled_split_worker


@asynccontextmanager
async def lifespan(app: FastAPI):
    worker_task = asyncio.create_task(
        scheduled_split_worker()
    )

    try:
        yield
    finally:
        worker_task.cancel()

        try:
            await worker_task
        except asyncio.CancelledError:
            pass


app = FastAPI(
    title="PaySplit API",
    description="Backend API for automated income distribution",
    version="1.0.0",
    lifespan=lifespan
)

# Allow the PaySplit frontend to communicate with this backend.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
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
app.include_router(transactions_router)
app.include_router(pay_schedule_router)
app.include_router(schedule_runner.router, prefix="/api/v1")


@app.get("/")
def root():
    return {"message": "Welcome to PaySplit API"}


@app.get("/health")
def health_check():
    return {"status": "healthy"}
