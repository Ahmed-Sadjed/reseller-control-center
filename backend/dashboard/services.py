from decimal import Decimal
from datetime import timedelta
from django.core.cache import cache
from django.db import transaction
from django.db.models import Sum, Count, Q, F
from django.db.models.functions import TruncMonth
from django.utils import timezone
from api.models import CustomUser, Order, CreditTransaction, Provider
from .models import ManualProductCredential


def get_dashboard_stats():
    """Compute overview dashboard statistics using aggregated queries (cached 120s)."""
    cache_key = 'dashboard_stats'
    cached = cache.get(cache_key)
    if cached:
        return cached

    reseller_stats = CustomUser.objects.filter(role='RESELLER').aggregate(
        total=Count('id'),
        active=Count('id', filter=Q(is_active=True)),
    )
    order_stats = Order.objects.aggregate(
        total=Count('id'),
        completed=Count('id', filter=Q(status='COMPLETED')),
        revenue=Sum('total_credits', filter=Q(status='COMPLETED')),
    )
    cred_stats = ManualProductCredential.objects.aggregate(
        total=Count('id'),
        available=Count('id', filter=Q(status='available')),
    )

    result = {
        'total_resellers': reseller_stats['total'],
        'active_resellers': reseller_stats['active'],
        'total_orders': order_stats['total'],
        'completed_orders': order_stats['completed'],
        'total_revenue': order_stats['revenue'] or Decimal('0.00'),
        'total_credentials': cred_stats['total'],
        'available_credentials': cred_stats['available'],
    }
    cache.set(cache_key, result, 120)
    return result


def get_top_resellers(limit=10):
    """Return top resellers ranked by completed order revenue (cached 120s)."""
    cache_key = f'dashboard_top_resellers:{limit}'
    cached = cache.get(cache_key)
    if cached:
        return cached

    result = list(
        CustomUser.objects.filter(role='RESELLER')
        .annotate(
            order_count=Count('orders', filter=Q(orders__status='COMPLETED')),
            total_revenue=Sum('orders__total_credits', filter=Q(orders__status='COMPLETED')),
        )
        .order_by('-total_revenue')[:limit]
    )
    cache.set(cache_key, result, 120)
    return result


def get_recent_activity(limit=20):
    """Return interleaved recent orders and credit transactions."""
    recent_orders = (
        Order.objects.select_related('reseller')
        .order_by('-created_at')[:limit]
    )
    recent_transactions = (
        CreditTransaction.objects.filter(actor='ADMIN')
        .select_related('reseller')
        .order_by('-created_at')[:limit]
    )

    activities = []
    for order in recent_orders:
        activities.append({
            'type': 'order',
            'description': f"Order #{str(order.uuid)[:8]} — {order.product_name_at_purchase}",
            'amount': order.total_credits,
            'user': order.reseller.username,
            'status': order.status,
            'created_at': order.created_at,
        })
    for txn in recent_transactions:
        activities.append({
            'type': 'credit',
            'description': txn.reason,
            'amount': txn.delta,
            'user': txn.reseller.username,
            'status': None,
            'created_at': txn.created_at,
        })

    activities.sort(key=lambda x: x['created_at'], reverse=True)
    return activities[:limit]


def get_revenue_chart_data(months=12):
    """Return monthly revenue data for charting."""
    now = timezone.now()
    start = now - timedelta(days=months * 30)

    monthly = (
        Order.objects.filter(status='COMPLETED', created_at__gte=start)
        .annotate(month=TruncMonth('created_at'))
        .values('month')
        .annotate(
            revenue=Sum('total_credits'),
            orders=Count('id'),
        )
        .order_by('month')
    )

    return [
        {
            'month': item['month'].strftime('%Y-%m'),
            'revenue': item['revenue'] or Decimal('0.00'),
            'orders': item['orders'],
        }
        for item in monthly
    ]


def get_provider_health():
    """Return health status for each active provider using aggregated queries (cached 60s)."""
    cache_key = 'dashboard_provider_health'
    cached = cache.get(cache_key)
    if cached:
        return cached

    since_24h = timezone.now() - timedelta(hours=24)
    providers = Provider.objects.filter(is_active=True).annotate(
        orders_24h=Count('products__orders', filter=Q(products__orders__created_at__gte=since_24h), distinct=True),
        failed_24h=Count('products__orders', filter=Q(products__orders__status='FAILED', products__orders__created_at__gte=since_24h), distinct=True),
    ).values('id', 'name', 'adapter_key', 'is_active', 'orders_24h', 'failed_24h')

    result = [
        {
            'id': p['id'],
            'name': p['name'],
            'adapter_key': p['adapter_key'],
            'is_active': p['is_active'],
            'orders_24h': p['orders_24h'],
            'failed_24h': p['failed_24h'],
            'error_rate': round(p['failed_24h'] / p['orders_24h'] * 100, 1) if p['orders_24h'] > 0 else 0,
        }
        for p in providers
    ]
    cache.set(cache_key, result, 60)
    return result


@transaction.atomic
def adjust_credits(reseller, amount, reason, admin_user):
    """
    Add or remove credits from a reseller's balance.
    Uses select_for_update for concurrency safety.
    """
    reseller = CustomUser.objects.select_for_update().get(id=reseller.id)

    if amount < 0 and reseller.credit_balance + amount < 0:
        raise ValueError(
            f"Cannot deduct {abs(amount)} credits. "
            f"Reseller only has {reseller.credit_balance} credits."
        )

    reseller.credit_balance += amount
    reseller.save()

    CreditTransaction.objects.create(
        reseller=reseller,
        delta=amount,
        balance_after=reseller.credit_balance,
        actor=CreditTransaction.Actor.ADMIN,
        reason=reason,
    )

    return reseller


def assign_manual_credential(product, reseller):
    """
    Find the next available credential for a manual product and assign it.
    Returns the credential or raises ValueError if out of stock.
    """
    credential = (
        ManualProductCredential.objects
        .filter(product=product, status='available')
        .select_for_update(skip_locked=True)
        .first()
    )

    if not credential:
        raise ValueError(f"Product '{product.name}' is out of stock (no available credentials).")

    credential.status = ManualProductCredential.Status.USED
    credential.assigned_to = reseller
    credential.assigned_at = timezone.now()
    credential.used_at = timezone.now()
    credential.save()

    return credential
