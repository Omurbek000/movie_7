"""
Корневые URL-маршруты проекта movie_7.
- /admin/      — Django admin
- /docs/       — Swagger UI документация API (drf-spectacular)
- /accounts/   — allauth (соцсети: Google, GitHub)
- /{lang}/...  — i18n маршруты приложения movie
"""
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import path, include
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from movie.media_views import media_urlpatterns

urlpatterns = i18n_patterns(
    path('admin/', admin.site.urls),
    path('', include('movie.urls')),
    path('docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('docs/schema/', SpectacularAPIView.as_view(), name='schema'),
    path('accounts/', include('allauth.urls')),
) + media_urlpatterns
