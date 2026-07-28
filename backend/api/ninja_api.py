"""
Django Ninja API v2 — Central Router & JWT Authentication
=========================================================
Reuses existing simplejwt AccessToken for seamless JWT auth.
Mounted at /api/v2/ alongside the existing DRF API at /api/.
"""
from ninja import NinjaAPI
from ninja.security import HttpBearer
from django.contrib.auth import get_user_model
from rest_framework_simplejwt.tokens import AccessToken
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

User = get_user_model()


class JWTAuth(HttpBearer):
    """Authenticate requests using the existing simplejwt access tokens."""

    def authenticate(self, request, token):
        try:
            access_token = AccessToken(token)
            user_id = access_token.payload.get('user_id')
            user = User.objects.get(id=user_id)
            request.user = user
            return user
        except (InvalidToken, TokenError, User.DoesNotExist):
            return None


api = NinjaAPI(
    title="Reseller Control Center API v2",
    version="2.0.0",
    description="High-performance Django Ninja implementation",
    urls_namespace="ninja-api",
    auth=JWTAuth(),
)

# ── Register routers ────────────────────────────────────────
from api.routers import (  # noqa: E402
    auth_router,
    catalog_router,
    orders_router,
    utils_router,
)

api.add_router("/auth/", auth_router)
api.add_router("/", catalog_router)
api.add_router("/orders/", orders_router)
api.add_router("/", utils_router)
