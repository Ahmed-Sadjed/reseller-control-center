"""
Auth Router — Login, Refresh, Logout, Profile
===============================================
Public endpoints (login/refresh) override global JWTAuth with auth=None.
Logout preserves token blacklisting from existing DRF implementation.
"""
from ninja import Router
from django.contrib.auth import authenticate
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from api.schemas import (
    LoginRequest, LoginResponse,
    RefreshRequest, RefreshResponse,
    UserProfileSchema, ErrorSchema, DetailSchema,
)

router = Router(tags=["Authentication"])


@router.post("/login", response={200: LoginResponse, 401: ErrorSchema}, auth=None)
def login(request, payload: LoginRequest):
    user = authenticate(username=payload.username, password=payload.password)
    if not user:
        return 401, {"error": "Invalid credentials"}
    refresh = RefreshToken.for_user(user)
    return 200, {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


@router.post("/refresh", response={200: RefreshResponse, 401: ErrorSchema}, auth=None)
def refresh(request, payload: RefreshRequest):
    # Validate token format before processing
    if not payload.refresh or len(payload.refresh.split('.')) != 3:
        return 401, {"error": "Token is invalid or expired"}
    try:
        refresh = RefreshToken(payload.refresh)
        return 200, {"access": str(refresh.access_token)}
    except TokenError:
        return 401, {"error": "Token is invalid or expired"}


@router.post("/logout", response={204: None, 400: ErrorSchema})
def logout(request):
    """Blacklist the refresh token (preserves existing DRF behavior)."""
    refresh_token = request.body
    import json
    try:
        body = json.loads(request.body)
        refresh_raw = body.get('refresh', '')
    except (json.JSONDecodeError, ValueError):
        return 400, {"error": "refresh token required"}

    if not refresh_raw:
        return 400, {"error": "refresh token required"}

    try:
        token = RefreshToken(refresh_raw)
        token.blacklist()
    except Exception:
        pass  # Best-effort blacklist, same as DRF view

    return 204, None


@router.get("/me", response=UserProfileSchema)
def me(request):
    user = request.user
    return UserProfileSchema(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        credit_balance=user.credit_balance,
    )
