import os
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView, SpectacularRedocView
from api.ninja_api import api as ninja_api

urlpatterns = [
    path('django-admin/', admin.site.urls),
    # Existing DRF API (v1 — untouched)
    path('api/', include('api.urls')),
    path('api/dashboard/', include('dashboard.urls')),
    path('api/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('api/docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('api/redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
    # Django Ninja API (v2 — parallel high-performance API)
    path('api/v2/', ninja_api.urls),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

if os.getenv('ENABLE_SILK', 'False') == 'True':
    urlpatterns += [path('silk/', include('silk.urls', namespace='silk'))]
