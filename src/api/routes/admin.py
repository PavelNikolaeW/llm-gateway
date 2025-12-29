"""Admin API routes for user and token management.

Endpoints:
- GET /admin/stats - Get global usage statistics
- GET /admin/users - List all users with stats
- GET /admin/users/{user_id} - Get user details
- PATCH /admin/users/{user_id}/limits - Set token limit
- POST /admin/users/{user_id}/tokens - Top-up/deduct tokens
- GET /admin/users/{user_id}/tokens/history - Get transaction history
"""

import logging
from datetime import date, datetime, timezone

from fastapi import APIRouter, Query

from src.api.dependencies import (
    AdminServiceDep,
    CurrentUserId,
    DbSession,
    IsAdmin,
)
from src.domain.config_service import CONFIG_KEYS, config_service
from src.domain.model_registry import model_registry
from src.shared.schemas import (
    GlobalStatsResponse,
    SetLimitRequest,
    TokenBalanceResponse,
    TokenTransactionResponse,
    TopUpTokensRequest,
    UserDetailsResponse,
    UserStatsResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get(
    "/stats",
    response_model=GlobalStatsResponse,
    summary="Get global usage statistics",
    description="Get aggregated usage stats for a date range. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
    },
)
async def get_global_stats(
    session: DbSession,
    is_admin: IsAdmin,
    service: AdminServiceDep,
    start_date: date = Query(..., description="Start date (YYYY-MM-DD)"),
    end_date: date = Query(..., description="End date (YYYY-MM-DD)"),
) -> GlobalStatsResponse:
    """Get global usage statistics.

    Args:
        session: Database session
        is_admin: Whether caller is admin
        service: Admin service dependency
        start_date: Start of date range (inclusive)
        end_date: End of date range (exclusive)

    Returns:
        Global stats with total tokens, active users, top models, avg latency

    Raises:
        ForbiddenError: If caller is not admin (403)
    """
    # Convert date to datetime at start of day
    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    # End date is exclusive, so we include the whole day
    end_dt = datetime.combine(end_date, datetime.min.time(), tzinfo=timezone.utc)

    return await service.get_global_stats(
        session=session,
        is_admin=is_admin,
        start_date=start_dt,
        end_date=end_dt,
    )


@router.get(
    "/users",
    response_model=list[UserStatsResponse],
    summary="List all users with stats",
    description="Get a paginated list of all users with dialog count and token usage stats. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
    },
)
async def list_users(
    session: DbSession,
    is_admin: IsAdmin,
    service: AdminServiceDep,
    skip: int = 0,
    limit: int = 20,
) -> list[UserStatsResponse]:
    """List all users with stats.

    Args:
        session: Database session
        is_admin: Whether caller is admin
        service: Admin service dependency
        skip: Number of records to skip
        limit: Maximum number of records

    Returns:
        List of user stats

    Raises:
        ForbiddenError: If caller is not admin (403)
    """
    return await service.list_users(
        session=session,
        is_admin=is_admin,
        skip=skip,
        limit=limit,
    )


@router.get(
    "/users/{user_id}",
    response_model=UserDetailsResponse,
    summary="Get user details",
    description="Get detailed information about a specific user. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
        404: {"description": "User not found"},
    },
)
async def get_user_details(
    user_id: int,
    session: DbSession,
    is_admin: IsAdmin,
    service: AdminServiceDep,
) -> UserDetailsResponse:
    """Get user details.

    Args:
        user_id: Target user ID
        session: Database session
        is_admin: Whether caller is admin
        service: Admin service dependency

    Returns:
        User details

    Raises:
        ForbiddenError: If caller is not admin (403)
        NotFoundError: If user not found (404)
    """
    return await service.get_user_details(
        session=session,
        user_id=user_id,
        is_admin=is_admin,
    )


@router.patch(
    "/users/{user_id}/limits",
    response_model=TokenBalanceResponse,
    summary="Set user token limit",
    description="Set the token limit for a user. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
        404: {"description": "User not found"},
    },
)
async def set_user_limit(
    user_id: int,
    data: SetLimitRequest,
    session: DbSession,
    admin_user_id: CurrentUserId,
    is_admin: IsAdmin,
    service: AdminServiceDep,
) -> TokenBalanceResponse:
    """Set token limit for a user.

    Args:
        user_id: Target user ID
        data: Limit request with new limit value
        session: Database session
        admin_user_id: Admin performing the action
        is_admin: Whether caller is admin
        service: Admin service dependency

    Returns:
        Updated balance

    Raises:
        ForbiddenError: If caller is not admin (403)
        NotFoundError: If user not found (404)
    """
    return await service.set_user_limit(
        session=session,
        user_id=user_id,
        limit=data.limit,
        admin_user_id=admin_user_id,
        is_admin=is_admin,
    )


@router.post(
    "/users/{user_id}/tokens",
    response_model=TokenBalanceResponse,
    summary="Top-up or deduct user tokens",
    description="Add or remove tokens from a user's balance. Positive = add, negative = deduct. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
        404: {"description": "User not found"},
    },
)
async def top_up_tokens(
    user_id: int,
    data: TopUpTokensRequest,
    session: DbSession,
    admin_user_id: CurrentUserId,
    is_admin: IsAdmin,
    service: AdminServiceDep,
) -> TokenBalanceResponse:
    """Top-up or deduct tokens for a user.

    Args:
        user_id: Target user ID
        data: Top-up request with amount
        session: Database session
        admin_user_id: Admin performing the action
        is_admin: Whether caller is admin
        service: Admin service dependency

    Returns:
        Updated balance

    Raises:
        ForbiddenError: If caller is not admin (403)
        NotFoundError: If user not found (404)
    """
    balance, _ = await service.top_up_tokens(
        session=session,
        user_id=user_id,
        amount=data.amount,
        admin_user_id=admin_user_id,
        is_admin=is_admin,
    )
    return balance


@router.get(
    "/users/{user_id}/tokens/history",
    response_model=list[TokenTransactionResponse],
    summary="Get user token transaction history",
    description="Get the token transaction history for a user. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
        404: {"description": "User not found"},
    },
)
async def get_token_history(
    user_id: int,
    session: DbSession,
    is_admin: IsAdmin,
    service: AdminServiceDep,
    skip: int = 0,
    limit: int = 100,
) -> list[TokenTransactionResponse]:
    """Get token transaction history for a user.

    Args:
        user_id: Target user ID
        session: Database session
        is_admin: Whether caller is admin
        service: Admin service dependency
        skip: Number of records to skip
        limit: Maximum number of records

    Returns:
        List of transactions ordered by created_at desc

    Raises:
        ForbiddenError: If caller is not admin (403)
        NotFoundError: If user not found (404)
    """
    return await service.get_token_history(
        session=session,
        user_id=user_id,
        is_admin=is_admin,
        skip=skip,
        limit=limit,
    )


@router.post(
    "/models/reload",
    summary="Reload model registry",
    description="Reload all models from database into memory. Use after editing models in admin panel.",
    responses={
        403: {"description": "Access denied - admin required"},
    },
)
async def reload_models(
    session: DbSession,
    is_admin: IsAdmin,
) -> dict:
    """Reload model registry from database.

    This endpoint reloads all models from the database into the in-memory
    model registry. Use this after adding, editing, or disabling models
    in the admin panel.

    Args:
        session: Database session
        is_admin: Whether caller is admin

    Returns:
        Success message with model count

    Raises:
        ForbiddenError: If caller is not admin (403)
    """
    await model_registry.load_models(session)
    models = model_registry.get_all_models()

    logger.info(f"Model registry reloaded: {len(models)} models")

    return {
        "status": "ok",
        "message": f"Reloaded {len(models)} models",
        "models": [m.name for m in models],
    }


@router.get(
    "/config",
    summary="Get all configuration values",
    description="Get all known configuration values with their sources (database or ENV). Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
    },
)
async def get_config(
    session: DbSession,
    is_admin: IsAdmin,
) -> list[dict]:
    """Get all configuration values.

    Returns list of config entries with:
    - key: Config key name
    - value: Value (masked if secret)
    - source: Where value comes from ('database', 'env', or 'none')
    - is_secret: Whether this is a secret value

    Raises:
        ForbiddenError: If caller is not admin (403)
    """
    configs = await config_service.get_all_configs(session)

    result = []
    for cfg in configs:
        value = cfg.value
        # Mask secret values
        if cfg.is_secret and value:
            value = value[:4] + "..." + value[-4:] if len(value) > 8 else "****"

        result.append(
            {
                "key": cfg.key,
                "value": value,
                "source": cfg.source,
                "is_secret": cfg.is_secret,
                "description": CONFIG_KEYS.get(cfg.key, {}).get("description", ""),
            }
        )

    return result


@router.post(
    "/config/init",
    summary="Initialize configs from environment",
    description="Copy configuration values from ENV variables to database. Admin only.",
    responses={
        403: {"description": "Access denied - admin required"},
    },
)
async def init_config(
    session: DbSession,
    is_admin: IsAdmin,
) -> dict:
    """Initialize configs from environment variables.

    Copies ENV values to database for keys that:
    - Have ENV values set
    - Don't already exist in database

    This allows managing configs through admin panel after initial setup.

    Returns:
        Count of configs initialized

    Raises:
        ForbiddenError: If caller is not admin (403)
    """
    count = await config_service.initialize_defaults(session)
    await session.commit()

    logger.info(f"Initialized {count} configs from environment")

    return {
        "status": "ok",
        "message": f"Initialized {count} configs from environment",
        "count": count,
    }
