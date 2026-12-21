"""Тестовый URL-конфиг с i18n-префиксом для APITestCase"""
from django.conf.urls.i18n import i18n_patterns
from django.contrib import admin
from django.urls import path, include

from .media_views import media_urlpatterns

urlpatterns = i18n_patterns(
    path('admin/', admin.site.urls),
    path('', include('movie.urls')),
) + media_urlpatterns
