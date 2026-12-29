from datetime import date

from django.utils import timezone
from django_filters.rest_framework import FilterSet, filters

from .models import Actor, Movie


def _shift_years(value, target_year):
    try:
        return value.replace(year=target_year)
    except ValueError:
        return date(target_year, 2, 28)


class MovieFilter(FilterSet):
    """Фильтрация фильмов: страна, жанр, режиссёр, актёр, год, длительность."""
    year_exact = filters.NumberFilter(field_name='year', lookup_expr='exact')
    year__gt = filters.NumberFilter(field_name='year', lookup_expr='gt')
    year__lt = filters.NumberFilter(field_name='year', lookup_expr='lt')
    year_gte = filters.NumberFilter(field_name='year', lookup_expr='gte')
    year_lte = filters.NumberFilter(field_name='year', lookup_expr='lte')

    class Meta:
        model = Movie
        fields = {
            'country': ['exact'],
            'genre': ['exact'],
            'director': ['exact'],
            'actor': ['exact'],
            'movie_time': ['gt', 'lt'],
        }


class ActorFilter(FilterSet):
    """Фильтрация актёров по вычисляемому возрасту"""
    actor_age = filters.NumberFilter(method='filter_age_exact', min_value=0)
    age_gte = filters.NumberFilter(method='filter_age_gte', min_value=0)
    age_lte = filters.NumberFilter(method='filter_age_lte', min_value=0)

    class Meta:
        model = Actor
        fields: list[str] = []

    def _cutoff(self, years_ago):
        years_ago = int(years_ago)
        today = timezone.localdate()
        target_year = today.year - years_ago
        if target_year < 1:
            return None
        return _shift_years(today, target_year)

    def filter_age_gte(self, queryset, name, value):
        cutoff = self._cutoff(int(value))
        if cutoff is None:
            return queryset.none()
        return queryset.filter(actor_birth_date__lte=cutoff)

    def filter_age_lte(self, queryset, name, value):
        cutoff = self._cutoff(int(value) + 1)
        if cutoff is None:
            return queryset
        return queryset.filter(actor_birth_date__gt=cutoff)

    def filter_age_exact(self, queryset, name, value):
        value = int(value)
        cutoff = self._cutoff(value)
        if cutoff is None:
            return queryset.none()
        next_cutoff = self._cutoff(value + 1)
        if next_cutoff is None:
            return queryset.filter(actor_birth_date__lte=cutoff)
        return queryset.filter(
            actor_birth_date__lte=cutoff,
            actor_birth_date__gt=next_cutoff,
        )