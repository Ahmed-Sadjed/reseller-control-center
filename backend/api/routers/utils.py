"""
Utility Router — Stats, Health, RQ, Device Check, Provider Endpoints
=====================================================================
Covers all remaining endpoints from the existing DRF API.
"""
import re
import logging
from ninja import Router, Query
from django.conf import settings
from django.core.cache import cache
from django.db import connection
from django.shortcuts import get_object_or_404
from rest_framework.permissions import AllowAny
from api.models import Product, Category, Provider
from api.schemas import StatsSchema, HealthSchema, CheckDeviceRequest, ErrorSchema

logger = logging.getLogger(__name__)
router = Router(tags=["Utilities"])

MAC_REGEX = re.compile(r'^([0-9A-Za-z]{2}:){5}[0-9A-Za-z]{2}$')


# ── Stats ────────────────────────────────────────────────────

@router.get("/stats", response=StatsSchema)
def stats(request):
    cache_key = 'stats_global'
    cached = cache.get(cache_key)

    if not cached:
        cached = {
            'total_products': Product.objects.filter(is_active=True).count(),
            'total_categories': Category.objects.filter(is_active=True).count(),
        }
        cache.set(cache_key, cached, 600)

    return StatsSchema(
        total_products=cached['total_products'],
        total_categories=cached['total_categories'],
        credit_balance=request.user.credit_balance,
    )


# ── Health Check (public) ────────────────────────────────────

@router.get("/health", response=HealthSchema, auth=None)
def health_check(request):
    try:
        connection.ensure_connection()
        db_ok = True
    except Exception:
        db_ok = False
    try:
        cache.set('health_check', 1, 5)
        cache_ok = cache.get('health_check') == 1
    except Exception:
        cache_ok = False
    try:
        from redis import Redis
        r = Redis(
            host=getattr(settings, 'REDIS_HOST', 'localhost'),
            port=int(getattr(settings, 'REDIS_PORT', 6379)),
            db=int(getattr(settings, 'REDIS_DB', 0)),
        )
        r.ping()
        rq_ok = True
    except Exception:
        rq_ok = False

    all_ok = db_ok and cache_ok and rq_ok
    return HealthSchema(
        status='healthy' if all_ok else 'unhealthy',
        database='ok' if db_ok else 'error',
        cache='ok' if cache_ok else 'error',
        rq_redis='ok' if rq_ok else 'error',
    )


# ── RQ Stats ─────────────────────────────────────────────────

@router.get("/rq", response=dict)
def rq_stats(request):
    from django_rq import get_queue
    from redis import Redis
    r = Redis(
        host=getattr(settings, 'REDIS_HOST', 'localhost'),
        port=int(getattr(settings, 'REDIS_PORT', 6379)),
        db=int(getattr(settings, 'REDIS_DB', 0)),
    )
    queue = get_queue('default')
    return {
        'default_queue': {
            'count': queue.count,
            'failed_count': queue.failed_job_registry.count,
            'started_count': queue.started_job_registry.count,
            'deferred_count': queue.deferred_job_registry.count,
            'scheduled_count': queue.scheduled_job_registry.count,
        },
        'redis_info': {
            'used_memory': r.info().get('used_memory_human', 'N/A'),
            'connected_clients': r.info().get('connected_clients', 0),
        },
    }


# ── Check Device ─────────────────────────────────────────────

@router.post("/check-device", response=dict)
def check_device(request, payload: CheckDeviceRequest):
    from api.device_services import check_device_by_mac
    data = check_device_by_mac(payload.mac, request.user)
    return data


# ── Golden Templates ─────────────────────────────────────────

@router.get("/golden-templates", response={200: dict, 400: ErrorSchema, 501: ErrorSchema})
def golden_templates(request, provider_id: int = Query(...)):
    provider = get_object_or_404(Provider, id=provider_id)
    if provider.adapter_key != 'golden_api':
        return 400, {"error": "Templates are only available for Golden API providers."}

    try:
        from api.providers import get_adapter_for_provider
        adapter = get_adapter_for_provider(provider)
        templates = adapter.get_templates()
        return 200, {"templates": templates}
    except AttributeError:
        return 501, {"error": "Adapter does not support templates."}
    except Exception as e:
        return 400, {"error": str(e)}


# ── Golden Domains ───────────────────────────────────────────

@router.get("/golden-domains", response={200: dict, 400: ErrorSchema, 501: ErrorSchema})
def golden_domains(request, provider_id: int = Query(...)):
    provider = get_object_or_404(Provider, id=provider_id)
    if provider.adapter_key != 'golden_api':
        return 400, {"error": "Domains are only available for Golden API providers."}

    try:
        from api.providers import get_adapter_for_provider
        adapter = get_adapter_for_provider(provider)
        domains = adapter.get_domains()
        return 200, {"domains": domains}
    except AttributeError:
        return 501, {"error": "Adapter does not support domains."}
    except Exception as e:
        return 400, {"error": str(e)}


# ── Promax Bouquets ──────────────────────────────────────────

@router.get("/promax-bouquets", response={200: dict, 400: ErrorSchema, 501: ErrorSchema})
def promax_bouquets(request, provider_id: int = Query(...)):
    provider = get_object_or_404(Provider, id=provider_id)
    if provider.adapter_key != 'promax':
        return 400, {"error": "Bouquets are only available for Promax providers."}

    try:
        from api.providers import get_adapter_for_provider
        adapter = get_adapter_for_provider(provider)
        bouquets = adapter.get_bouquets()
        return 200, {"bouquets": bouquets}
    except AttributeError:
        return 501, {"error": "Adapter does not support bouquets."}
    except Exception as e:
        return 400, {"error": str(e)}
