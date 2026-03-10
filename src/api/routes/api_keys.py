"""
API Key Routes

REST endpoints for managing API keys.
"""

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.database.models import User
from src.services.api_key_service import (
    SCOPE_BUNDLES,
    ApiKeyScope,
    ApiKeyService,
    get_api_key_service,
)

router = APIRouter(tags=["API Keys"])

from src.api.schemas.misc_schemas import (
    ApiKeyResponse,
    CreateApiKeyRequest,
    CreateApiKeyResponse,
    RotateKeyResponse,
    UpdateScopesRequest,
)

# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("", response_model=CreateApiKeyResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def create_api_key(
    request: Request,
    body: CreateApiKeyRequest,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """
    Create a new API key.

    The plain key is only returned once in this response. Store it securely.

    **Scope Bundles:**
    - `read_only`: Read access to portfolio, analysis, market data
    - `trading`: Read/write portfolio, market data, paper trading
    - `full_access`: All scopes except live trading and admin

    **Individual Scopes:**
    - `read:portfolio`, `write:portfolio`
    - `read:analysis`, `execute:analysis`
    - `read:market`
    - `paper:trading`, `live:trading`
    - `read:account`, `write:account`
    """
    user_id = current_user.id

    # Validate scope bundle
    if body.scope_bundle and body.scope_bundle not in SCOPE_BUNDLES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid scope bundle. Available: {list(SCOPE_BUNDLES.keys())}",
        )

    # Parse scopes
    scopes = None
    if body.scopes:
        try:
            scopes = [ApiKeyScope(s) for s in body.scopes]
        except ValueError as e:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid scope: {e}",
            )

    # Create key
    plain_key, api_key = service.create_key(
        user_id=user_id,
        name=body.name,
        scopes=scopes,
        scope_bundle=body.scope_bundle,
        expires_in_days=body.expires_in_days,
    )

    return CreateApiKeyResponse(
        key=plain_key,
        key_info=ApiKeyResponse(
            key_id=api_key.key_id,
            name=api_key.name,
            key_prefix=api_key.key_prefix,
            scopes=[s.value for s in api_key.scopes],
            created_at=api_key.created_at.isoformat(),
            expires_at=api_key.expires_at.isoformat() if api_key.expires_at else None,
            is_active=api_key.is_active,
        ),
    )


@router.get("", response_model=list[ApiKeyResponse])
@limiter.limit("30/minute")
def list_api_keys(
    request: Request,
    active_only: bool = True,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """List all API keys for the current user."""
    user_id = current_user.id
    keys = service.get_user_keys(user_id, active_only=active_only)

    return [
        ApiKeyResponse(
            key_id=k.key_id,
            name=k.name,
            key_prefix=k.key_prefix,
            scopes=[s.value for s in k.scopes],
            created_at=k.created_at.isoformat(),
            expires_at=k.expires_at.isoformat() if k.expires_at else None,
            is_active=k.is_active,
            last_used_at=k.last_used_at.isoformat() if k.last_used_at else None,
            usage_count=k.usage_count,
        )
        for k in keys
    ]


@router.get("/scopes", response_model=dict)
@limiter.limit("30/minute")
def list_available_scopes(request: Request):
    """
    List all available scopes and scope bundles.

    Use this to understand what permissions you can grant to API keys.
    """
    return {
        "scopes": [s.value for s in ApiKeyScope],
        "bundles": {name: [s.value for s in scopes] for name, scopes in SCOPE_BUNDLES.items()},
    }


@router.get("/{key_id}", response_model=ApiKeyResponse)
@limiter.limit("30/minute")
def get_api_key(
    request: Request,
    key_id: str,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """Get details of a specific API key."""
    user_id = current_user.id
    api_key = service.get_key(key_id)

    if not api_key or api_key.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    return ApiKeyResponse(
        key_id=api_key.key_id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        scopes=[s.value for s in api_key.scopes],
        created_at=api_key.created_at.isoformat(),
        expires_at=api_key.expires_at.isoformat() if api_key.expires_at else None,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at.isoformat() if api_key.last_used_at else None,
        usage_count=api_key.usage_count,
    )


@router.patch("/{key_id}/scopes", response_model=ApiKeyResponse)
@limiter.limit("20/minute")
def update_api_key_scopes(
    request: Request,
    key_id: str,
    body: UpdateScopesRequest,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """Update the scopes of an API key."""
    user_id = current_user.id

    try:
        scopes = [ApiKeyScope(s) for s in body.scopes]
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid scope: {e}",
        )

    api_key = service.update_key_scopes(key_id, user_id, scopes)
    if not api_key:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    return ApiKeyResponse(
        key_id=api_key.key_id,
        name=api_key.name,
        key_prefix=api_key.key_prefix,
        scopes=[s.value for s in api_key.scopes],
        created_at=api_key.created_at.isoformat(),
        expires_at=api_key.expires_at.isoformat() if api_key.expires_at else None,
        is_active=api_key.is_active,
        last_used_at=api_key.last_used_at.isoformat() if api_key.last_used_at else None,
        usage_count=api_key.usage_count,
    )


@router.post("/{key_id}/rotate", response_model=RotateKeyResponse)
@limiter.limit("20/minute")
def rotate_api_key(
    request: Request,
    key_id: str,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """
    Rotate an API key.

    Creates a new key with the same settings and revokes the old one.
    The old key will immediately stop working.
    """
    user_id = current_user.id
    result = service.rotate_key(key_id, user_id)

    if not result:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )

    new_plain_key, new_key = result

    return RotateKeyResponse(
        new_key=new_plain_key,
        key_info=ApiKeyResponse(
            key_id=new_key.key_id,
            name=new_key.name,
            key_prefix=new_key.key_prefix,
            scopes=[s.value for s in new_key.scopes],
            created_at=new_key.created_at.isoformat(),
            expires_at=new_key.expires_at.isoformat() if new_key.expires_at else None,
            is_active=new_key.is_active,
        ),
    )


@router.post("/{key_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("20/minute")
def revoke_api_key(
    request: Request,
    key_id: str,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """
    Revoke an API key.

    The key will immediately stop working but remains in history.
    """
    user_id = current_user.id
    success = service.revoke_key(key_id, user_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
@limiter.limit("20/minute")
def delete_api_key(
    request: Request,
    key_id: str,
    current_user: User = Depends(get_current_user),
    service: ApiKeyService = Depends(get_api_key_service),
):
    """
    Permanently delete an API key.

    The key will be removed from history.
    """
    user_id = current_user.id
    success = service.delete_key(key_id, user_id)

    if not success:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="API key not found",
        )


# =============================================================================
# API KEY AUTH DEPENDENCY
# =============================================================================


def get_api_key_user(
    request: Request,
    x_api_key: str | None = Header(None, alias="X-API-Key"),
    authorization: str | None = Header(None),
) -> dict | None:
    """
    Dependency to authenticate via API key.

    Looks for API key in X-API-Key header or Bearer token.
    Returns user dict if valid, None if no key provided.
    Raises 401 if invalid key.
    """
    # Try X-API-Key header first
    api_key = x_api_key

    # Fall back to Bearer token if it looks like an API key
    if not api_key and authorization:
        parts = authorization.split()
        if len(parts) == 2 and parts[0].lower() == "bearer":
            token = parts[1]
            if token.startswith("sk_"):
                api_key = token

    if not api_key:
        return None

    service = get_api_key_service()
    ip_address = request.client.host if request.client else None
    validation = service.validate_key(api_key, ip_address)

    if not validation.valid:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=validation.error or "Invalid API key",
        )

    # Return user-like dict for compatibility
    return {
        "sub": validation.user_id,
        "api_key": validation.key,
        "auth_type": "api_key",
    }


def require_scope(scope: ApiKeyScope):
    """
    Dependency factory to require a specific scope.

    Usage:
        @router.get("/data")
        async def get_data(
            user: dict = Depends(require_scope(ApiKeyScope.READ_PORTFOLIO))
        ):
            ...
    """

    def _check_scope(
        user: dict = Depends(get_api_key_user),
    ) -> dict:
        if not user:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="API key required",
            )

        api_key = user.get("api_key")
        if api_key and not api_key.has_scope(scope):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required scope: {scope.value}",
            )

        return user

    return _check_scope
