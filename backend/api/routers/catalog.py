"""
Catalog Router — Categories & Products
========================================
Preserves full-text search, versioned caching, and optimized
select_related/prefetch_related from the existing DRF views.
"""
from hashlib import md5
from typing import Optional, List
from ninja import Router, Query
from django.core.cache import cache
from django.db.models import Prefetch, Count, Q
from django.shortcuts import get_object_or_404
from django.contrib.postgres.search import SearchQuery, SearchRank
from api.models import Product, ProductVariant, Category
from api.schemas import (
    PublicCategorySchema, PublicProductSchema, ProductSchema,
)

router = Router(tags=["Products & Catalog"])


def _get_catalog_version():
    from api.signals import get_catalog_version
    return get_catalog_version()


def _cache_key(prefix, request):
    version = _get_catalog_version()
    params = sorted(request.GET.items())
    return f'{prefix}:v{version}:{md5(str(params).encode()).hexdigest()}'


# ── Categories ───────────────────────────────────────────────

@router.get("/categories", response=List[PublicCategorySchema])
def list_categories(request):
    version = _get_catalog_version()
    cache_key = f'category_list_v2:v{version}'
    cached = cache.get(cache_key)
    if cached:
        return cached

    categories = (
        Category.objects
        .filter(is_active=True)
        .annotate(
            product_count=Count('products', filter=Q(products__is_active=True)),
        )
        .only('id', 'name', 'slug', 'image', 'is_active', 'sort_order')
    )

    result = [PublicCategorySchema.model_validate(c).model_dump() for c in categories]
    cache.set(cache_key, result, 600)
    return result


# ── Products (paginated, full-text search) ───────────────────

@router.get("/products", response=dict)
def list_products(
    request,
    search: Optional[str] = Query(None),
    category: Optional[str] = Query(None),
    provider: Optional[int] = Query(None),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    cache_key = _cache_key('product_list_v2', request)
    cached = cache.get(cache_key)
    if cached:
        return cached

    products = (
        Product.objects
        .filter(is_active=True)
        .select_related('category', 'provider')
        .annotate(
            available_credentials=Count(
                'manual_credentials',
                filter=Q(manual_credentials__status='available'),
                distinct=True,
            ),
        )
        .prefetch_related(
            Prefetch(
                'variants',
                queryset=ProductVariant.objects.filter(is_active=True).annotate(
                    stock_count=Count(
                        'manual_credentials',
                        filter=Q(manual_credentials__status='available'),
                        distinct=True,
                    ),
                ),
                to_attr='active_variants',
            ),
        )
        .only(
            'id', 'name', 'category_id', 'provider_id', 'description',
            'image', 'is_active', 'is_manual', 'price_in_credits',
            'external_pack_id', 'duration_months', 'search_vector',
            'created_at', 'updated_at',
        )
    )

    # Full-text search (PostgreSQL tsvector, matching existing DRF logic)
    if search and search.strip():
        search = search.strip()
        tsquery = ' & '.join(f'{w}:*' for w in search.split())
        query = SearchQuery(tsquery, search_type='raw', config='simple')
        products = (
            products
            .annotate(rank=SearchRank('search_vector', query))
            .filter(search_vector=query)
            .order_by('-rank')
        )

    if category and category.strip():
        products = products.filter(category__slug=category.strip())

    if provider:
        products = products.filter(provider_id=provider)

    # Manual pagination matching DRF PageNumberPagination format
    total_count = products.count()
    offset = (page - 1) * page_size
    page_qs = products[offset:offset + page_size]

    results = [PublicProductSchema.model_validate(p).model_dump() for p in page_qs]

    # Build next/previous URLs (match DRF format)
    base_url = request.build_absolute_uri(request.path)
    next_url = None
    previous_url = None
    if offset + page_size < total_count:
        next_url = f'{base_url}?page={page + 1}&page_size={page_size}'
    if page > 1:
        previous_url = f'{base_url}?page={page - 1}&page_size={page_size}'

    response_data = {
        'count': total_count,
        'next': next_url,
        'previous': previous_url,
        'results': results,
    }
    cache.set(cache_key, response_data, 60)
    return response_data


# ── Single Product ───────────────────────────────────────────

@router.get("/products/{product_id}", response=ProductSchema)
def get_product(request, product_id: int):
    product = get_object_or_404(
        Product.objects
        .select_related('category', 'provider')
        .prefetch_related(
            Prefetch(
                'variants',
                queryset=ProductVariant.objects.filter(is_active=True),
                to_attr='active_variants',
            ),
        ),
        id=product_id,
        is_active=True,
    )
    # Annotate available credentials manually for single product
    from dashboard.models import ManualProductCredential
    product.available_credentials = ManualProductCredential.objects.filter(
        product=product,
        status='available',
    ).count()
    return ProductSchema.model_validate(product)
