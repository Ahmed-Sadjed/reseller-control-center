"""
Orders Router — Purchase, Order History, Credentials
======================================================
Delegates to existing services (reserve_phase, fulfill_sync, etc.)
to avoid duplicating any business logic. Preserves idempotency,
ASYNC_THRESHOLD, and partial fulfillment behavior.
"""
import logging
from typing import Optional
from ninja import Router, Query
from django.conf import settings
from django.shortcuts import get_object_or_404
from django.db.models import Q
from api.models import Order, Credential
from api.services import reserve_phase, fulfill_sync, check_idempotency, InsufficientCredits
from api.tasks import fulfill_order_async
from api.serializers import PurchaseSerializer as DRFPurchaseSerializer
from api.schemas import (
    PurchaseRequest, OrderListSchema, OrderDetailSchema,
    OrderStatusSchema, CredentialSchema, CredentialListSchema,
    ErrorSchema,
)

logger = logging.getLogger(__name__)
router = Router(tags=["Orders & Purchases"])


# ── Purchase ─────────────────────────────────────────────────

@router.post("/purchase", response={201: dict, 202: dict, 400: ErrorSchema, 409: dict})
def purchase(request, payload: PurchaseRequest):
    # 1. Idempotency key is required (matches existing DRF behavior)
    idempotency_key = (
        request.META.get('HTTP_IDEMPOTENCY_KEY')
        or request.headers.get('Idempotency-Key')
    )
    if not idempotency_key:
        return 400, {"error": "Idempotency-Key header is required."}

    # 2. Check idempotency replay
    existing_order = check_idempotency(request.user, idempotency_key)
    if existing_order:
        return 409, {
            "order_id": str(existing_order.uuid),
            "status": existing_order.status,
            "message": "Idempotent request. Original order returned.",
        }

    # 3. Validate via existing DRF serializer for variant lookup + HotPlayer rules
    #    (reusing the battle-tested validation, not reimplementing)
    from rest_framework.test import APIRequestFactory
    drf_data = {
        'variant_id': payload.variant_id,
        'quantity': payload.quantity,
        'mac': payload.mac or '',
        'note': payload.note or '',
        'username': payload.username or '',
        'password': payload.password or '',
        'template_id': payload.template_id,
        'dns_domain_id': payload.dns_domain_id,
    }
    serializer = DRFPurchaseSerializer(data=drf_data)
    if not serializer.is_valid():
        # Flatten DRF errors into a single message
        errors = serializer.errors
        first_error = next(iter(errors.values()))[0] if errors else 'Validation failed'
        return 400, {"error": str(first_error)}

    variant = serializer.validated_data['variant_id']  # resolved to model instance
    quantity = serializer.validated_data['quantity']
    mac = serializer.validated_data.get('mac', '') or ''
    note = serializer.validated_data.get('note', '') or ''
    username_field = serializer.validated_data.get('username', '') or ''
    password_field = serializer.validated_data.get('password', '') or ''
    template_id = serializer.validated_data.get('template_id')
    dns_domain_id = serializer.validated_data.get('dns_domain_id')

    # 4. Reserve phase (deduct credits, create order)
    try:
        order = reserve_phase(request.user, variant, quantity, idempotency_key)
    except InsufficientCredits as e:
        return 400, {"error": str(e)}

    # 5. Fulfillment — sync vs async based on ASYNC_THRESHOLD
    if quantity <= settings.ASYNC_THRESHOLD:
        credentials, failure = fulfill_sync(
            order, mac=mac, note=note, username=username_field,
            password=password_field, template_id=template_id,
            dns_domain_id=dns_domain_id,
        )
        if not credentials and failure:
            return 400, {"error": failure}

        cred_data = [CredentialSchema.from_orm_instance(c).dict() for c in credentials]
        response_data = {
            "order_id": str(order.uuid),
            "status": order.status,
            "credentials": cred_data,
        }
        if failure:
            response_data["partial_failure"] = True
            response_data["failure_reason"] = failure
        return 201, response_data
    else:
        fulfill_order_async.delay(
            order.id, mac=mac, note=note, username=username_field,
            password=password_field, template_id=template_id,
            dns_domain_id=dns_domain_id,
        )
        return 202, {
            "order_id": str(order.uuid),
            "status": "PENDING",
        }


# ── Order List ───────────────────────────────────────────────

@router.get("/", response=dict)
def list_orders(
    request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    orders = (
        Order.objects
        .filter(reseller=request.user)
        .select_related('product', 'variant')
        .order_by('-created_at')
    )

    total_count = orders.count()
    offset = (page - 1) * page_size
    page_qs = orders[offset:offset + page_size]

    results = [OrderListSchema.from_orm_instance(o) for o in page_qs]

    base_url = request.build_absolute_uri(request.path)
    next_url = f'{base_url}?page={page + 1}&page_size={page_size}' if offset + page_size < total_count else None
    previous_url = f'{base_url}?page={page - 1}&page_size={page_size}' if page > 1 else None

    return {
        'count': total_count,
        'next': next_url,
        'previous': previous_url,
        'results': [r.dict() for r in results],
    }


# ── Order Detail ─────────────────────────────────────────────

@router.get("/{uuid}", response=OrderDetailSchema)
def get_order(request, uuid: str):
    order = get_object_or_404(Order, uuid=uuid, reseller=request.user)
    return OrderDetailSchema.from_orm_instance(order)


# ── Order Credentials ────────────────────────────────────────

@router.get("/{uuid}/credentials", response={200: list, 400: ErrorSchema})
def get_order_credentials(request, uuid: str):
    order = get_object_or_404(Order, uuid=uuid, reseller=request.user)
    if order.status != Order.Status.COMPLETED:
        return 400, {"error": "Order is not completed."}
    credentials = Credential.objects.filter(order=order).select_related(
        'order__product__provider', 'order__variant',
    )
    return 200, [CredentialSchema.from_orm_instance(c).dict() for c in credentials]


# ── Order Status (polling) ───────────────────────────────────

@router.get("/{uuid}/status", response=OrderStatusSchema)
def get_order_status(request, uuid: str):
    order = get_object_or_404(Order, uuid=uuid, reseller=request.user)
    return OrderStatusSchema(
        order_id=str(order.uuid),
        status=order.status,
        failure_reason=order.failure_reason,
    )


# ── Credential List (all user credentials) ──────────────────

@router.get("/credentials/list", response=dict)
def list_credentials(
    request,
    provider: Optional[str] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    credentials = (
        Credential.objects
        .filter(
            order__reseller=request.user,
            order__status=Order.Status.COMPLETED,
        )
        .select_related('order__product__provider', 'order__variant')
        .only(
            'id', 'streaming_username', 'm3u_url', 'data', 'expires_at',
            'is_revoked', 'created_at',
            'order__uuid', 'order__created_at', 'order__product_name_at_purchase',
            'order__product_id',
            'order__product__id', 'order__product__provider_id',
            'order__product__provider__adapter_key',
            'order__product__provider__extra_config',
            'order__variant__id',
        )
        .order_by('-created_at')
    )

    if provider:
        credentials = credentials.filter(
            order__product__provider__adapter_key=provider,
        )

    total_count = credentials.count()
    offset = (page - 1) * page_size
    page_qs = credentials[offset:offset + page_size]

    results = [CredentialListSchema.from_orm_instance(c).dict() for c in page_qs]

    base_url = request.build_absolute_uri(request.path)
    next_url = f'{base_url}?page={page + 1}&page_size={page_size}' if offset + page_size < total_count else None
    previous_url = f'{base_url}?page={page - 1}&page_size={page_size}' if page > 1 else None

    return {
        'count': total_count,
        'next': next_url,
        'previous': previous_url,
        'results': results,
    }
