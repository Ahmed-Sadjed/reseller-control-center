from django.core.cache import cache
from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from django.contrib.postgres.search import SearchVector
from .models import Product, ProductVariant, Category, Order


# ── Versioned cache key helpers ──────────────────────────────
# Instead of cache.delete_pattern() (O(N) Redis SCAN, breaks on
# Upstash), we bump a version counter. Old keys expire naturally.

def get_catalog_version():
    """Return the current catalog cache version (int)."""
    return cache.get('catalog_version', 0)


def bump_catalog_version():
    """Increment catalog version so all old cache keys become stale."""
    try:
        cache.incr('catalog_version')
    except ValueError:
        cache.set('catalog_version', 1, None)


def invalidate_dashboard_caches():
    """Delete dashboard-specific cache keys (fixed key names, O(1))."""
    cache.delete_many([
        'dashboard_stats',
        'dashboard_top_resellers',
        'dashboard_provider_health',
        'dashboard_category_list',
        'category_list',
        'stats_global',
    ])


# ── Signals ──────────────────────────────────────────────────

@receiver([post_save, post_delete], sender=Product)
@receiver([post_save, post_delete], sender=ProductVariant)
@receiver([post_save, post_delete], sender=Category)
def invalidate_catalog_cache(sender, **kwargs):
    bump_catalog_version()
    invalidate_dashboard_caches()


@receiver([post_save], sender=Order)
def invalidate_order_related_cache(sender, **kwargs):
    """Invalidate dashboard stats when orders change status."""
    invalidate_dashboard_caches()


@receiver(post_save, sender=Product)
def update_search_vector(sender, instance, **kwargs):
    Product.objects.filter(pk=instance.pk).update(
        search_vector=SearchVector('name', weight='A', config='simple')
        + SearchVector('description', weight='B', config='simple')
    )
