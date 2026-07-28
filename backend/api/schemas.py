"""
Pydantic V2 Schemas for Django Ninja API v2
============================================
Replaces DRF serializers. Uses @staticmethod factory methods
to resolve computed fields from ORM objects.
"""
import re
from decimal import Decimal
from datetime import datetime
from typing import Optional, List, Any
from pydantic import BaseModel, Field, field_validator, ConfigDict
from ninja import Schema


# ═══════════════════════════════════════════
# Auth & User
# ═══════════════════════════════════════════

class LoginRequest(Schema):
    username: str
    password: str


class LoginResponse(Schema):
    refresh: str
    access: str


class RefreshRequest(Schema):
    refresh: str


class RefreshResponse(Schema):
    access: str


class UserProfileSchema(Schema):
    id: int
    username: str
    email: str
    role: str
    credit_balance: Decimal


# ═══════════════════════════════════════════
# Categories
# ═══════════════════════════════════════════

class CategorySchema(Schema):
    """Full category schema (admin views)."""
    id: int
    name: str
    slug: str
    description: str = ''
    image: Optional[str] = None
    is_active: bool
    sort_order: int
    product_count: int = 0

    @staticmethod
    def from_orm_instance(obj) -> 'CategorySchema':
        return CategorySchema(
            id=obj.id,
            name=obj.name,
            slug=obj.slug,
            description=obj.description or '',
            image=obj.image.url if obj.image else None,
            is_active=obj.is_active,
            sort_order=obj.sort_order,
            product_count=getattr(obj, 'product_count', 0),
        )


class PublicCategorySchema(Schema):
    """Minimal category for public storefront."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    slug: str
    image: Optional[str] = None
    product_count: int = 0

    @staticmethod
    def resolve_image(obj):
        return obj.image.url if obj.image else None

    @staticmethod
    def resolve_product_count(obj):
        return getattr(obj, 'product_count', 0)


# ═══════════════════════════════════════════
# Product Variants
# ═══════════════════════════════════════════

class ProductVariantSchema(Schema):
    model_config = ConfigDict(from_attributes=True)
    id: int
    duration_months: Optional[int] = None
    display_name: str
    external_pack_id: Optional[int] = None
    price_in_credits: Decimal
    is_active: bool
    stock_count: Optional[int] = None

    @staticmethod
    def resolve_display_name(obj):
        if getattr(obj, 'is_lifetime', False):
            return 'Lifetime'
        elif obj.duration_months is not None:
            return obj.get_duration_months_display()
        return '—'

    @staticmethod
    def resolve_stock_count(obj):
        return getattr(obj, 'stock_count', None)


# ═══════════════════════════════════════════
# Products
# ═══════════════════════════════════════════

class ProductSchema(Schema):
    """Full product schema with all admin fields."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category: int
    category_name: str
    category_slug: str
    provider: int
    provider_name: str
    provider_key: str
    description: str = ''
    image: Optional[str] = None
    thumbnail_url: Optional[str] = None
    is_active: bool
    is_manual: bool
    available_credentials: Optional[int] = None
    variants: List[ProductVariantSchema]
    created_at: datetime

    @staticmethod
    def resolve_category(obj):
        return obj.category_id or 0

    @staticmethod
    def resolve_category_name(obj):
        return obj.category.name if obj.category else ''

    @staticmethod
    def resolve_category_slug(obj):
        return obj.category.slug if obj.category else ''

    @staticmethod
    def resolve_provider(obj):
        return obj.provider_id or 0

    @staticmethod
    def resolve_provider_name(obj):
        return obj.provider.name if obj.provider else ''

    @staticmethod
    def resolve_provider_key(obj):
        return obj.provider.adapter_key if obj.provider else ''

    @staticmethod
    def resolve_image(obj):
        return obj.image.url if obj.image else None

    @staticmethod
    def resolve_thumbnail_url(obj):
        try:
            return obj.image.url if obj.image else None
        except Exception:
            return None

    @staticmethod
    def resolve_available_credentials(obj):
        return getattr(obj, 'available_credentials', None)

    @staticmethod
    def resolve_variants(obj):
        active = getattr(obj, 'active_variants', None)
        if active is not None:
            return active
        return obj.variants.filter(is_active=True)


class PublicProductSchema(Schema):
    """Minimal product for public storefront (matches PublicProductSerializer)."""
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    category_name: str
    category_slug: str
    thumbnail_url: Optional[str] = None
    is_manual: bool
    price_in_credits: Optional[Decimal] = None
    duration_months: Optional[int] = None
    external_pack_id: Optional[int] = None
    variants: List[ProductVariantSchema]
    created_at: datetime

    @staticmethod
    def resolve_category_name(obj):
        return obj.category.name if obj.category else ''

    @staticmethod
    def resolve_category_slug(obj):
        return obj.category.slug if obj.category else ''

    @staticmethod
    def resolve_thumbnail_url(obj):
        try:
            return obj.image.url if obj.image else None
        except Exception:
            return None

    @staticmethod
    def resolve_variants(obj):
        active = getattr(obj, 'active_variants', None)
        if active is not None:
            return active
        return obj.variants.filter(is_active=True)


# ═══════════════════════════════════════════
# Purchase
# ═══════════════════════════════════════════

class PurchaseRequest(Schema):
    variant_id: int
    quantity: int = Field(ge=1, le=50, description="Quantity 1–50")
    mac: Optional[str] = None
    note: Optional[str] = None
    username: Optional[str] = None
    password: Optional[str] = None
    template_id: Optional[int] = None
    dns_domain_id: Optional[int] = None

    @field_validator('mac')
    @classmethod
    def validate_mac(cls, v):
        if v is None or v == '':
            return v
        pattern = re.compile(r'^([0-9A-Za-z]{2}:){5}[0-9A-Za-z]{2}$')
        if not pattern.match(v):
            raise ValueError('Invalid MAC address. Use format XX:XX:XX:XX:XX:XX')
        return v.upper()


# ═══════════════════════════════════════════
# Orders
# ═══════════════════════════════════════════

class OrderListSchema(Schema):
    id: int
    uuid: str
    product_name_at_purchase: str
    quantity: int
    total_credits: Decimal
    status: str
    created_at: datetime

    @staticmethod
    def from_orm_instance(obj) -> 'OrderListSchema':
        return OrderListSchema(
            id=obj.id,
            uuid=str(obj.uuid),
            product_name_at_purchase=obj.product_name_at_purchase,
            quantity=obj.quantity,
            total_credits=obj.total_credits,
            status=obj.status,
            created_at=obj.created_at,
        )


class OrderDetailSchema(Schema):
    id: int
    uuid: str
    product_name_at_purchase: str
    unit_price_at_purchase: Decimal
    quantity: int
    total_credits: Decimal
    status: str
    failure_reason: Optional[str] = None
    created_at: datetime

    @staticmethod
    def from_orm_instance(obj) -> 'OrderDetailSchema':
        return OrderDetailSchema(
            id=obj.id,
            uuid=str(obj.uuid),
            product_name_at_purchase=obj.product_name_at_purchase,
            unit_price_at_purchase=obj.unit_price_at_purchase,
            quantity=obj.quantity,
            total_credits=obj.total_credits,
            status=obj.status,
            failure_reason=obj.failure_reason,
            created_at=obj.created_at,
        )


class OrderStatusSchema(Schema):
    order_id: str
    status: str
    failure_reason: Optional[str] = None


# ═══════════════════════════════════════════
# Credentials
# ═══════════════════════════════════════════

class CredentialSchema(Schema):
    """Full credential detail (matches CredentialSerializer)."""
    id: int
    username: Optional[str] = None
    password: Optional[str] = None
    url: Optional[str] = None
    dns_domain: str = ''
    m3u_url: str = ''
    expires_at: Optional[datetime] = None
    provider_adapter_key: Optional[str] = None
    credential_data: dict = {}
    provider_config: dict = {}
    product_id: Optional[int] = None

    @staticmethod
    def from_orm_instance(obj) -> 'CredentialSchema':
        from api.utils import decrypt_password, extract_base_url

        decrypted_password = decrypt_password(obj.encrypted_password)
        url = extract_base_url(obj.m3u_url)

        # Build credential_data
        cred_data = dict(obj.data) if obj.data else {}
        if decrypted_password:
            cred_data['secret_password'] = decrypted_password
        cred_data['url'] = url

        # Provider adapter key
        provider_adapter_key = None
        try:
            if obj.order.product and obj.order.product.provider:
                provider_adapter_key = obj.order.product.provider.adapter_key
        except Exception:
            pass

        # Provider config (display schema)
        provider_config = {}
        data = dict(obj.data) if obj.data else {}
        if data.get('manual'):
            cred_type = data.get('credential_type', '')
            if cred_type == 'username_password':
                provider_config = {
                    'fields': [
                        {'key': 'username', 'label': 'USERNAME'},
                        {'key': 'secret_password', 'label': 'PASSWORD', 'type': 'secret'},
                    ]
                }
            elif cred_type == 'single_code':
                provider_config = {
                    'fields': [
                        {'key': 'code', 'label': 'ACTIVATION CODE'},
                    ]
                }
        elif data.get('whatsapp'):
            provider_config = {
                'fields': [
                    {'key': 'wa_link', 'label': 'OPEN WHATSAPP', 'type': 'url'},
                    {'key': 'message', 'label': 'MESSAGE'},
                ]
            }
        else:
            try:
                provider = obj.order.product.provider
                if provider and provider.extra_config:
                    provider_config = provider.extra_config.get('display', {})
            except Exception:
                pass

        return CredentialSchema(
            id=obj.id,
            username=obj.streaming_username,
            password=decrypted_password,
            url=url,
            dns_domain=obj.dns_domain,
            m3u_url=obj.m3u_url,
            expires_at=obj.expires_at,
            provider_adapter_key=provider_adapter_key,
            credential_data=cred_data,
            provider_config=provider_config,
            product_id=obj.order.product_id if obj.order else None,
        )


class CredentialListSchema(Schema):
    """Credential in list view (matches CredentialListSerializer)."""
    id: int
    username: Optional[str] = None
    url: Optional[str] = None
    expires_at: Optional[datetime] = None
    is_revoked: bool
    provider_adapter_key: Optional[str] = None
    product_name: str
    order_uuid: str
    order_created: datetime
    credential_data: dict = {}
    provider_config: dict = {}
    created_at: datetime
    product_id: Optional[int] = None

    @staticmethod
    def from_orm_instance(obj) -> 'CredentialListSchema':
        from api.utils import extract_base_url

        url = extract_base_url(obj.m3u_url)
        data = dict(obj.data) if obj.data else {}
        data['url'] = url

        provider_adapter_key = None
        try:
            if obj.order.product and obj.order.product.provider:
                provider_adapter_key = obj.order.product.provider.adapter_key
        except Exception:
            pass

        provider_config = {}
        if data.get('whatsapp'):
            provider_config = {
                'fields': [
                    {'key': 'wa_link', 'label': 'OPEN WHATSAPP', 'type': 'url'},
                    {'key': 'message', 'label': 'MESSAGE'},
                ]
            }
        else:
            try:
                provider = obj.order.product.provider
                if provider and provider.extra_config:
                    provider_config = provider.extra_config.get('display', {})
            except Exception:
                pass

        return CredentialListSchema(
            id=obj.id,
            username=obj.streaming_username,
            url=url,
            expires_at=obj.expires_at,
            is_revoked=obj.is_revoked,
            provider_adapter_key=provider_adapter_key,
            product_name=obj.order.product_name_at_purchase,
            order_uuid=str(obj.order.uuid),
            order_created=obj.order.created_at,
            credential_data=data,
            provider_config=provider_config,
            created_at=obj.created_at,
            product_id=obj.order.product_id,
        )


# ═══════════════════════════════════════════
# Stats
# ═══════════════════════════════════════════

class StatsSchema(Schema):
    total_products: int
    total_categories: int
    credit_balance: Decimal


# ═══════════════════════════════════════════
# Health
# ═══════════════════════════════════════════

class HealthSchema(Schema):
    status: str
    database: str
    cache: str
    rq_redis: str


# ═══════════════════════════════════════════
# Device Check
# ═══════════════════════════════════════════

class CheckDeviceRequest(Schema):
    mac: str

    @field_validator('mac')
    @classmethod
    def validate_mac(cls, v):
        v = v.strip()
        if not v:
            raise ValueError('MAC address is required.')
        pattern = re.compile(r'^([0-9A-Za-z]{2}:){5}[0-9A-Za-z]{2}$')
        if not pattern.match(v):
            raise ValueError('Invalid MAC address. Use format XX:XX:XX:XX:XX:XX')
        return v.upper()


# ═══════════════════════════════════════════
# Pagination wrapper (matches DRF format)
# ═══════════════════════════════════════════

class PaginatedResponse(Schema):
    """Matches DRF PageNumberPagination response shape."""
    count: int
    next: Optional[str] = None
    previous: Optional[str] = None
    results: List[Any]


# ═══════════════════════════════════════════
# Generic error / success
# ═══════════════════════════════════════════

class ErrorSchema(Schema):
    error: str


class DetailSchema(Schema):
    detail: str
