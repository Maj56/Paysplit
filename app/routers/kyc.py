
import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    status
)

from sqlalchemy.orm import Session

from app.dependencies import get_db, get_current_user
from app.models.user import User

from app.schemas.kyc import (
    KYCSubmitRequest,
    DedicatedAccountProvisionRequest,
    KYCResponse
)

from app.services.kyc_service import (
    KYCService,
    KYCServiceError
)

from app.services.ninja_service import NinjaAPIError
from app.services.flutterwave_service import FlutterwaveError


logger = logging.getLogger(__name__)


router = APIRouter(
    prefix="/api/v1/kyc",
    tags=["KYC Verification"]
)


@router.post(
    "/verify",
    response_model=KYCResponse,
    status_code=status.HTTP_200_OK
)
async def verify_identity(
    payload: KYCSubmitRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        service = KYCService(db)

        return await service.submit_kyc(
            user=current_user,
            payload=payload
        )

    except KYCServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except NinjaAPIError as error:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Identity verification provider is unavailable."
        ) from error

    except Exception as error:
        logger.exception(
            "Unexpected KYC verification error for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during KYC verification."
        ) from error


@router.post(
    "/account/provision",
    response_model=KYCResponse,
    status_code=status.HTTP_200_OK
)
async def provision_virtual_account(
    payload: DedicatedAccountProvisionRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        service = KYCService(db)

        return await service.provision_existing_verified_user(
            user=current_user,
            payload=payload
        )

    except KYCServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except FlutterwaveError as error:
        logger.exception(
            "Virtual account provisioning failed for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Virtual account provisioning is currently unavailable."
        ) from error

    except Exception as error:
        logger.exception(
            "Unexpected account provisioning error for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during account provisioning."
        ) from error


@router.get(
    "/account",
    response_model=KYCResponse,
    status_code=status.HTTP_200_OK
)
async def get_virtual_account(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        service = KYCService(db)

        return service.get_dedicated_account(
            user=current_user
        )

    except KYCServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except Exception as error:
        logger.exception(
            "Virtual account retrieval failed for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Unable to retrieve your virtual account."
        ) from error


@router.post(
    "/account/retry",
    response_model=KYCResponse,
    status_code=status.HTTP_200_OK
)
async def retry_virtual_account(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    try:
        service = KYCService(db)

        return await service.retry_dedicated_account(
            user=current_user
        )

    except KYCServiceError as error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(error)
        ) from error

    except FlutterwaveError as error:
        logger.exception(
            "Virtual account recovery failed for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Virtual account recovery is currently unavailable."
        ) from error

    except Exception as error:
        logger.exception(
            "Unexpected virtual account recovery error for user %s",
            current_user.id
        )

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="An unexpected error occurred during account recovery."
        ) from error
