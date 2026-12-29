import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from datetime import date, timedelta
from unittest import skipUnless
from unittest.mock import patch
from urllib.parse import urlsplit

import redis
from django.conf import settings as django_settings
from django.contrib.admin.sites import AdminSite
from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache, caches
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, connection, connections, transaction
from django.test import (
    RequestFactory,
    SimpleTestCase,
    TestCase,
    TransactionTestCase,
    override_settings,
)
from django.utils import timezone
from PIL import Image
from rest_framework import status
from rest_framework.test import APIClient
from rest_framework.test import APITestCase as DRFAPITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from .admin import MovieAdmin
from .models import (
    Actor,
    Country,
    Director,
    Favorite,
    FavoriteMovie,
    Genre,
    History,
    Moments,
    Movie,
    MovieLanguage,
    Rating,
    calculate_age,
)
from .throttles import WriteScopedRateThrottle

Profile = get_user_model()

ROOT_URLCONF = 'movie.tests_i18n_urls'


def make_image_upload(name='image.png', size=(10, 10), fmt='PNG',
                      content_type='image/png'):
    buffer = io.BytesIO()
    Image.new('RGB', size, 'red').save(buffer, format=fmt)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=content_type)


class APITestCase(DRFAPITestCase):
    """APITestCase с чистым кэшем: throttle-лимиты не переносятся между тестами."""

    def _pre_setup(self):
        cache.clear()
        super()._pre_setup()  # type: ignore[misc]


@override_settings(ROOT_URLCONF='my_project.urls')
class RootRedirectTest(SimpleTestCase):
    """Редирект с корня сайта на Swagger UI."""

    def test_root_redirects_to_swagger_ui(self):
        response = self.client.get('/')
        self.assertEqual(response.status_code, status.HTTP_302_FOUND)
        self.assertEqual(response['Location'], '/en/docs/')

        followed = self.client.get('/', follow=True)
        self.assertEqual(followed.status_code, status.HTTP_200_OK)


class MiddlewareOrderTest(SimpleTestCase):
    """LocaleMiddleware должен идти после SessionMiddleware и до CommonMiddleware."""

    def test_locale_middleware_between_session_and_common(self):
        middleware = list(django_settings.MIDDLEWARE)
        session = middleware.index(
            'django.contrib.sessions.middleware.SessionMiddleware'
        )
        locale = middleware.index('django.middleware.locale.LocaleMiddleware')
        common = middleware.index(
            'django.middleware.common.CommonMiddleware'
        )
        self.assertLess(session, locale)
        self.assertLess(locale, common)


# ==================== ТЕСТЫ МОДЕЛЕЙ ====================

class ModelStrTest(TestCase):
    """Тест __str__ методов моделей"""

    def setUp(self):
        self.profile = Profile.objects.create_user(
            username='testuser', password='testpass123',
            first_name='Иван', last_name='Петров'
        )
        self.country = Country.objects.create(country_name='Россия')
        self.director = Director.objects.create(
            director_name='Таранов', director_bio='Био',
            director_birth_date=date(1980, 1, 1),
        )
        self.actor = Actor.objects.create(
            actor_name='Сидоров', actor_bio='Био',
            actor_birth_date=date(1995, 1, 1),
        )
        self.genre = Genre.objects.create(genre_name='Комедия')
        self.movie = Movie.objects.create(
            movie_name='Тест Фильм', year=2024,
            movie_time=120, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=123',
            movie_image='test.jpg'
        )
        self.movie.country.add(self.country)
        self.movie.director.add(self.director)
        self.movie.actor.add(self.actor)
        self.movie.genre.add(self.genre)

    def test_profile_str(self):
        self.assertEqual(str(self.profile), 'Иван Петров')

    def test_profile_str_without_names(self):
        user = Profile.objects.create_user(username='nameless', password='pass123')
        self.assertEqual(str(user), 'nameless')

    def test_country_str(self):
        self.assertEqual(str(self.country), 'Россия')

    def test_director_str(self):
        self.assertEqual(str(self.director), 'Таранов')

    def test_actor_str(self):
        self.assertEqual(str(self.actor), 'Сидоров')

    def test_genre_str(self):
        self.assertEqual(str(self.genre), 'Комедия')

    def test_movie_str(self):
        self.assertEqual(str(self.movie), 'Тест Фильм')

    def test_movie_language_str(self):
        lang = MovieLanguage.objects.create(
            language='ru', movie=self.movie
        )
        self.assertIn('Russian', str(lang))
        self.assertIn('Тест Фильм', str(lang))

    def test_moments_str(self):
        moment = Moments.objects.create(
            movie=self.movie, movie_moment='movie_moment/test.jpg'
        )
        self.assertIn('Тест Фильм', str(moment))

    def test_rating_str(self):
        rating = Rating.objects.create(
            user=self.profile, movie=self.movie,
            stars=8, text='Отличный фильм'
        )
        self.assertIn('Иван', str(rating))
        self.assertIn('Тест Фильм', str(rating))

    def test_favorite_str(self):
        fav = Favorite.objects.create(user=self.profile)
        self.assertEqual(str(fav), 'Иван Петров')

    def test_favorite_movie_str(self):
        fav = Favorite.objects.create(user=self.profile)
        fav_movie = FavoriteMovie.objects.create(favorite=fav, movie=self.movie)
        self.assertIn('Тест Фильм', str(fav_movie))

    def test_history_str(self):
        history = History.objects.create(user=self.profile, movie=self.movie)
        self.assertIn('Иван', str(history))
        self.assertIn('Тест Фильм', str(history))


class MovieRatingTest(TestCase):
    """Тесты методов рейтинга фильма"""

    def setUp(self):
        self.profile = Profile.objects.create_user(
            username='user1', password='pass123'
        )
        self.profile2 = Profile.objects.create_user(
            username='user2', password='pass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='test.jpg'
        )

    def test_get_avg_rating_no_ratings(self):
        self.assertEqual(self.movie.get_avg_rating(), 0)

    def test_get_avg_rating_with_ratings(self):
        Rating.objects.create(user=self.profile, movie=self.movie, stars=8, text='Хорош')
        Rating.objects.create(user=self.profile2, movie=self.movie, stars=6, text='Норм')
        avg = self.movie.get_avg_rating()
        self.assertEqual(avg, 7.0)

    def test_get_count_people(self):
        self.assertEqual(self.movie.get_count_people(), 0)
        Rating.objects.create(user=self.profile, movie=self.movie, stars=5, text='Ок')
        self.assertEqual(self.movie.get_count_people(), 1)


# ==================== ТЕСТЫ API ====================
# URLs используют i18n_patterns, поэтому все URL-ы с префиксом /en/

@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RegisterTest(APITestCase):
    """Тест регистрации пользователя"""

    def setUp(self):
        self.data = {
            'username': 'newuser',
            'email': 'new@test.com',
            'password': 'strongpass123',
            'first_name': 'Новый',
            'last_name': 'Пользователь',
        }

    def test_register_success(self):
        response = self.client.post('/en/register/', self.data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['user']['username'], 'newuser')

    def test_register_duplicate_username(self):
        Profile.objects.create_user(username='newuser', password='pass123')
        response = self.client.post('/en/register/', self.data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_self_upgrade_status_on_register(self):
        data = {**self.data, 'username': 'proviaapi', 'email': 'pro@test.com', 'status': 'pro'}
        response = self.client.post('/en/register/', data)
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Profile.objects.get(username='proviaapi').status, 'simple')

    def test_register_duplicate_email(self):
        Profile.objects.create_user(
            username='existing', email='new@test.com', password='pass123'
        )
        response = self.client.post('/en/register/', self.data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_register_duplicate_email_case_insensitive(self):
        Profile.objects.create_user(
            username='existing', email='new@test.com', password='pass123'
        )
        data = {**self.data, 'email': 'NEW@TEST.COM'}
        response = self.client.post('/en/register/', data)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)

    def test_register_multiple_users_without_email(self):
        first = {**self.data, 'username': 'noemail1', 'email': ''}
        second = {**self.data, 'username': 'noemail2', 'email': ''}
        self.assertEqual(
            self.client.post('/en/register/', first).status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            self.client.post('/en/register/', second).status_code,
            status.HTTP_201_CREATED,
        )

    def test_db_constraint_blocks_duplicate_email(self):
        Profile.objects.create_user(
            username='existing', email='new@test.com', password='pass123'
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Profile.objects.create_user(
                username='duplicate', email='NEW@test.com', password='pass123'
            )


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class LoginTest(APITestCase):
    """Тест входа в систему"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='loginuser', password='loginpass123'
        )
        self.data = {'username': 'loginuser', 'password': 'loginpass123'}

    def test_login_success(self):
        response = self.client.post('/en/login/', self.data)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)
        self.assertEqual(response.data['user']['username'], 'loginuser')

    def test_login_wrong_password(self):
        response = self.client.post('/en/login/', {'username': 'loginuser', 'password': 'wrong'})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_login_nonexistent_user(self):
        response = self.client.post('/en/login/', {'username': 'nobody', 'password': 'pass'})
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class LogoutTest(APITestCase):
    """Тест выхода из системы"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='logoutuser', password='logoutpass123'
        )
        refresh = RefreshToken.for_user(self.user)
        self.refresh_token = str(refresh)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

    def test_logout_success(self):
        response = self.client.post('/en/logout/', {'refresh': self.refresh_token})
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_logout_no_token(self):
        response = self.client.post('/en/logout/', {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_invalid_token(self):
        response = self.client.post('/en/logout/', {'refresh': 'invalid_token'})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_logout_cannot_blacklist_other_users_token(self):
        other = Profile.objects.create_user(
            username='otherlogout', password='otherpass123'
        )
        other_refresh = RefreshToken.for_user(other)
        response = self.client.post('/en/logout/', {
            'refresh': str(other_refresh)
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

        self.client.credentials()
        refresh_response = self.client.post('/en/token/refresh/', {
            'refresh': str(other_refresh)
        })
        self.assertEqual(refresh_response.status_code, status.HTTP_200_OK)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class MovieAPITest(APITestCase):
    """Тесты API фильмов"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='moviefan', password='moviepass123'
        )
        self.country = Country.objects.create(country_name='США')
        self.genre = Genre.objects.create(genre_name='Боевик')
        self.director = Director.objects.create(
            director_name='Нолан', director_bio='Био',
            director_birth_date=date(1970, 1, 1),
        )
        self.actor = Actor.objects.create(
            actor_name='ДиКаприо', actor_bio='Био',
            actor_birth_date=date(1975, 1, 1),
        )
        self.movie = Movie.objects.create(
            movie_name='Интерстеллар', year=2014,
            movie_time=169, descriptions='Космос',
            movie_trailer='https://youtube.com/watch?v=abc',
            movie_image='interstellar.jpg', status_movie='simple'
        )
        self.movie.country.add(self.country)
        self.movie.genre.add(self.genre)
        self.movie.director.add(self.director)
        self.movie.actor.add(self.actor)

    def test_movie_list(self):
        response = self.client.get('/en/movie/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_movie_detail(self):
        response = self.client.get(f'/en/movie/{self.movie.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['movie_name'], 'Интерстеллар')

    def test_movie_search(self):
        response = self.client.get('/en/movie/?search=Интерстеллар')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_movie_filter_by_genre(self):
        response = self.client.get(f'/en/movie/?genre={self.genre.id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)

    def test_movie_filter_by_country(self):
        response = self.client.get(f'/en/movie/?country={self.country.id}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 1)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class CountryAPITest(APITestCase):
    """Тесты API стран"""

    def setUp(self):
        self.country = Country.objects.create(country_name='Франция')
        self.movie = Movie.objects.create(
            movie_name='Французский фильм', year=2020,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='fr.jpg'
        )
        self.movie.country.add(self.country)

    def test_country_list(self):
        response = self.client.get('/en/country/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_country_detail(self):
        response = self.client.get(f'/en/country/{self.country.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('countries', response.data)
        self.assertEqual(response.data['countries']['count'], 1)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class NestedPaginationQueryTest(APITestCase):
    """P1-10: пагинация вложенных списков и отсутствие N+1"""

    def setUp(self):
        self.country = Country.objects.create(country_name='Германия')
        self.genre = Genre.objects.create(genre_name='Драма')
        self.movies = []
        for index in range(15):
            movie = Movie.objects.create(
                movie_name=f'Фильм {index}', year=2020,
                movie_time=100, descriptions='Описание',
                movie_trailer='https://youtube.com/watch?v=1',
                movie_image=f'movie_{index}.jpg', status_movie='simple'
            )
            movie.country.add(self.country)
            movie.genre.add(self.genre)
            self.movies.append(movie)
        self.movie = self.movies[0]
        for index in range(15):
            user = Profile.objects.create_user(
                username=f'nested_user_{index}', password='nestedpass123'
            )
            Rating.objects.create(
                user=user, movie=self.movie, stars=(index % 10) + 1,
                text=f'Отзыв {index}'
            )

    def test_country_detail_paginates_movies(self):
        response = self.client.get(
            f'/en/country/{self.country.id}/?page=1&page_size=5'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['country_name'], 'Германия')
        page = response.data['countries']
        self.assertEqual(page['count'], 15)
        self.assertEqual(len(page['results']), 5)
        self.assertIsNone(page['previous'])
        self.assertIsNotNone(page['next'])
        self.assertIn('page=2', page['next'])
        self.assertIn('page_size=5', page['next'])
        self.assertEqual(
            [item['id'] for item in page['results']],
            [movie.id for movie in self.movies[:5]]
        )

        response = self.client.get(
            f'/en/country/{self.country.id}/?page=3&page_size=5'
        )
        page = response.data['countries']
        self.assertEqual(len(page['results']), 5)
        self.assertIsNone(page['next'])
        self.assertIsNotNone(page['previous'])
        self.assertEqual(
            [item['id'] for item in page['results']],
            [movie.id for movie in self.movies[10:]]
        )

    def test_country_detail_query_count_is_constant(self):
        with self.assertNumQueries(5):
            response = self.client.get(
                f'/en/country/{self.country.id}/?page=2&page_size=5'
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['countries']['results']), 5)

    def test_movie_detail_paginates_ratings(self):
        response = self.client.get(
            f'/en/movie/{self.movie.id}/?page=1&page_size=5'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        page = response.data['ratings']
        self.assertEqual(page['count'], 15)
        self.assertEqual(len(page['results']), 5)
        self.assertIsNone(page['previous'])
        self.assertIsNotNone(page['next'])
        self.assertIn('page=2', page['next'])
        self.assertIn('page_size=5', page['next'])
        self.assertEqual(float(response.data['avg_rating']), 4.67)
        self.assertEqual(response.data['count_people'], 15)

        response = self.client.get(
            f'/en/movie/{self.movie.id}/?page=3&page_size=5'
        )
        page = response.data['ratings']
        self.assertEqual(len(page['results']), 5)
        self.assertIsNone(page['next'])
        self.assertIsNotNone(page['previous'])

    def test_movie_detail_query_count_is_constant(self):
        with self.assertNumQueries(9):
            response = self.client.get(
                f'/en/movie/{self.movie.id}/?page=2&page_size=5'
            )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['ratings']['results']), 5)

    def test_movie_admin_queryset_annotates_ratings(self):
        admin_user = Profile.objects.create_superuser(
            username='nested_admin', email='nested_admin@example.com',
            password='adminpass123'
        )
        reply_user = Profile.objects.create_user(
            username='nested_reply', password='nestedpass123'
        )
        Rating.objects.create(
            user=reply_user, movie=self.movie,
            parent=self.movie.ratings.first(), stars=10, text='Ответ'
        )
        unrated_movie = Movie.objects.create(
            movie_name='Без оценок', year=2021,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='unrated.jpg'
        )
        model_admin = MovieAdmin(Movie, AdminSite())
        request = RequestFactory().get('/admin/movie/movie/')
        request.user = admin_user

        with self.assertNumQueries(1):
            movies = list(model_admin.get_queryset(request).order_by('id'))
        with self.assertNumQueries(0):
            stats = [
                (model_admin.get_avg_rating(movie),
                 model_admin.get_count_people(movie))
                for movie in movies
            ]
        by_id = {
            movie.id: (float(avg), count)
            for movie, (avg, count) in zip(movies, stats, strict=True)
        }
        self.assertEqual(by_id[self.movie.id], (4.67, 15))
        self.assertEqual(by_id[unrated_movie.id], (0, 0))


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RatingAPITest(APITestCase):
    """Тесты API рейтингов"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='rater', password='ratepass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм для рейтинга', year=2023,
            movie_time=120, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='rate.jpg'
        )
        self.refresh = RefreshToken.for_user(self.user)

    def test_create_rating_authenticated(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/rating/', {
            'movie': self.movie.id,
            'stars': 9,
            'text': 'Шедевр!'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rating.objects.count(), 1)

    def test_create_rating_unauthenticated(self):
        response = self.client.post('/en/rating/', {
            'movie': self.movie.id,
            'stars': 9,
            'text': 'Шедевр!'
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_rating_stars_validation(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/rating/', {
            'movie': self.movie.id,
            'stars': 11,
            'text': 'Слишком много'
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_duplicate_root_rating_rejected(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        first = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'stars': 9, 'text': 'Первый'
        })
        second = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'stars': 1, 'text': 'Второй'
        })
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Rating.objects.count(), 1)

    def test_reply_to_rating_allowed(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        first = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'stars': 9, 'text': 'Первый'
        })
        parent = Rating.objects.get()
        reply = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'parent': parent.id, 'stars': 5, 'text': 'Ответ'
        })
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reply.status_code, status.HTTP_201_CREATED)
        self.assertEqual(self.movie.get_count_people(), 1)

    def test_parent_must_belong_to_same_movie(self):
        other_movie = Movie.objects.create(
            movie_name='Другой фильм', year=2022,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='other.jpg'
        )
        parent = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8, text='Оценка'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/rating/', {
            'movie': other_movie.id, 'parent': parent.id, 'stars': 5, 'text': 'Ответ'
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_cannot_set_self_as_parent(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        rating = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8, text='Оценка'
        )
        response = self.client.patch(f'/en/rating/{rating.id}/', {
            'parent': rating.id
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        rating.refresh_from_db()
        self.assertIsNone(rating.parent)

    def test_cannot_create_cycle_with_descendant(self):
        root = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8, text='Корень'
        )
        child = Rating.objects.create(
            user=self.user, movie=self.movie, parent=root, stars=7, text='Ответ'
        )
        grandchild = Rating.objects.create(
            user=self.user, movie=self.movie, parent=child, stars=6, text='Ответ 2'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.patch(f'/en/rating/{root.id}/', {
            'parent': grandchild.id
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        root.refresh_from_db()
        self.assertIsNone(root.parent)

    def test_rating_validation_for_root_and_reply(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        root_without_stars = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'text': 'Без оценки'
        })
        self.assertEqual(
            root_without_stars.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertIn('stars', root_without_stars.data)

        root = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'stars': 9
        })
        self.assertEqual(root.status_code, status.HTTP_201_CREATED)
        self.assertEqual(root.data['text'], '')

        reply = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'parent': root.data['id'],
            'text': 'Ответ без оценки',
        })
        self.assertEqual(reply.status_code, status.HTTP_201_CREATED)
        self.assertIsNone(reply.data['stars'])

        empty_reply = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'parent': root.data['id'], 'stars': 5
        })
        self.assertEqual(
            empty_reply.status_code, status.HTTP_400_BAD_REQUEST
        )
        self.assertIn('text', empty_reply.data)

    def test_rating_db_check_constraints(self):
        for stars in (0, 11, None):
            with self.subTest(stars=stars):
                with self.assertRaises(IntegrityError):
                    with transaction.atomic():
                        Rating.objects.create(
                            user=self.user, movie=self.movie,
                            stars=stars, text='Некорректно',
                        )
        root = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8
        )
        self.assertEqual(root.text, '')
        reply = Rating.objects.create(
            user=self.user, movie=self.movie, parent=root, text='Ответ'
        )
        self.assertIsNone(reply.stars)

    def test_rating_parent_related_name(self):
        root = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8
        )
        reply = Rating.objects.create(
            user=self.user, movie=self.movie, parent=root, text='Ответ'
        )
        self.assertEqual(list(root.replies.all()), [reply])

    def test_max_nesting_depth_enforced(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        root = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'stars': 9, 'text': 'Уровень 0'
        })
        self.assertEqual(root.status_code, status.HTTP_201_CREATED)
        parent_id = Rating.objects.get().id
        for level in range(1, 4):
            reply = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'parent': parent_id,
                'stars': 5, 'text': f'Уровень {level}'
            })
            self.assertEqual(reply.status_code, status.HTTP_201_CREATED)
            parent_id = reply.data['id']

        too_deep = self.client.post('/en/rating/', {
            'movie': self.movie.id, 'parent': parent_id,
            'stars': 5, 'text': 'Слишком глубоко'
        })
        self.assertEqual(too_deep.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(Rating.objects.count(), 4)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class FavoriteAPITest(APITestCase):
    """Тесты API избранного"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='favuser', password='favpass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Любимый фильм', year=2022,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='fav.jpg'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

    def test_create_favorite(self):
        response = self.client.post('/en/favorite/', {'user': self.user.id})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_add_movie_to_favorite(self):
        fav = Favorite.objects.create(user=self.user)
        response = self.client.post('/en/favorite_movie/', {
            'favorite': fav.id,
            'movie': self.movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(FavoriteMovie.objects.count(), 1)

    def test_favorite_only_own(self):
        other_user = Profile.objects.create_user(
            username='other', password='other123'
        )
        Favorite.objects.create(user=other_user)
        response = self.client.get('/en/favorite/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 0)

    def test_create_favorite_is_idempotent(self):
        first = self.client.post('/en/favorite/', {})
        second = self.client.post('/en/favorite/', {})
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_200_OK)
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)

    def test_duplicate_favorite_movie_rejected(self):
        self.client.post('/en/favorite_movie/', {'movie': self.movie.id})
        response = self.client.post('/en/favorite_movie/', {'movie': self.movie.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(FavoriteMovie.objects.count(), 1)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class UniquenessRaceTest(APITestCase):
    """Гонки на уникальности: IntegrityError из БД превращается в 400/200, а не 500."""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='raceuser', email='race@test.com', password='racepass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм для гонок', year=2023,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='race.jpg'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}'
        )

    def test_rating_create_race_returns_400_and_keeps_transaction_usable(self):
        payload = {'movie': self.movie.id, 'stars': 9, 'text': 'Шедевр!'}
        with patch(
            'movie.serializers.Rating.objects.create',
            side_effect=IntegrityError('duplicate root rating'),
        ):
            response = self.client.post('/en/rating/', payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie', response.data)
        self.assertEqual(Rating.objects.count(), 0)

        retry = self.client.post('/en/rating/', payload)
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Rating.objects.count(), 1)

    def test_rating_update_race_returns_400(self):
        root = Rating.objects.create(
            user=self.user, movie=self.movie, stars=9, text='Корень'
        )
        reply = Rating.objects.create(
            user=self.user, movie=self.movie, parent=root, stars=7, text='Ответ'
        )
        with patch(
            'movie.models.Rating.save',
            side_effect=IntegrityError('duplicate root rating'),
        ):
            response = self.client.patch(
                f'/en/rating/{reply.id}/', {'parent': None}, format='json'
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie', response.data)
        reply.refresh_from_db()
        self.assertEqual(reply.parent_id, root.id)

    def test_favorite_get_or_create_race_returns_existing(self):
        favorite = Favorite.objects.create(user=self.user)
        with patch(
            'movie.views.Favorite.objects.get_or_create',
            side_effect=IntegrityError('duplicate favorite'),
        ):
            response = self.client.post('/en/favorite/', {})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['id'], favorite.id)
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)

    def test_favorite_movie_create_race_returns_400(self):
        payload = {'movie': self.movie.id}
        with patch(
            'movie.serializers.FavoriteMovie.objects.create',
            side_effect=IntegrityError('duplicate favorite movie'),
        ):
            response = self.client.post('/en/favorite_movie/', payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie', response.data)
        self.assertEqual(FavoriteMovie.objects.count(), 0)

        retry = self.client.post('/en/favorite_movie/', payload)
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)
        self.assertEqual(FavoriteMovie.objects.count(), 1)

    def test_favorite_movie_update_race_returns_400(self):
        other_movie = Movie.objects.create(
            movie_name='Другой фильм', year=2023,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='race2.jpg'
        )
        favorite = Favorite.objects.create(user=self.user)
        favorite_movie = FavoriteMovie.objects.create(
            favorite=favorite, movie=self.movie
        )
        with patch(
            'movie.models.FavoriteMovie.save',
            side_effect=IntegrityError('duplicate favorite movie'),
        ):
            response = self.client.patch(
                f'/en/favorite_movie/{favorite_movie.id}/',
                {'movie': other_movie.id},
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie', response.data)
        favorite_movie.refresh_from_db()
        self.assertEqual(favorite_movie.movie_id, self.movie.id)

    def test_register_race_returns_400(self):
        payload = {
            'username': 'raceuser2',
            'email': 'race2@test.com',
            'password': 'strongpass123',
        }
        with patch(
            'movie.serializers.Profile.objects.create_user',
            side_effect=IntegrityError('duplicate username or email'),
        ):
            response = self.client.post('/en/register/', payload)
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Profile.objects.filter(username='raceuser2').exists())

        retry = self.client.post('/en/register/', payload)
        self.assertEqual(retry.status_code, status.HTTP_201_CREATED)
        self.assertTrue(Profile.objects.filter(username='raceuser2').exists())

    def test_profile_email_update_race_returns_400(self):
        with patch(
            'movie.models.Profile.save',
            side_effect=IntegrityError('duplicate email'),
        ):
            response = self.client.patch(
                f'/en/user/{self.user.id}/', {'email': 'newrace@test.com'}
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'race@test.com')


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class WriteThrottleTest(APITestCase):
    """Rate-limit write-endpoint'ов: rating, history, favorite, upload."""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='throttleuser', email='throttle@test.com',
            password='throttlepass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм для лимитов', year=2023,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='throttle.jpg'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}'
        )

    def test_rating_write_throttled_read_not_throttled(self):
        with patch.object(WriteScopedRateThrottle, 'THROTTLE_RATES',
                          {'rating': '2/min'}):
            root = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'stars': 9, 'text': 'Корень'
            })
            reply = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'parent': root.data['id'],
                'stars': 8, 'text': 'Ответ'
            })
            blocked = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'parent': root.data['id'],
                'stars': 7, 'text': 'Лишний'
            })
            read = self.client.get('/en/rating/')
        self.assertEqual(root.status_code, status.HTTP_201_CREATED)
        self.assertEqual(reply.status_code, status.HTTP_201_CREATED)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(read.status_code, status.HTTP_200_OK)
        self.assertEqual(Rating.objects.count(), 2)

    def test_history_write_throttled(self):
        with patch.object(WriteScopedRateThrottle, 'THROTTLE_RATES',
                          {'history': '1/min'}):
            first = self.client.post('/en/history/', {'movie': self.movie.id})
            blocked = self.client.post('/en/history/', {'movie': self.movie.id})
            read = self.client.get('/en/history/')
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(read.status_code, status.HTTP_200_OK)
        self.assertEqual(History.objects.count(), 1)

    def test_favorite_scope_shared_by_favorite_and_favorite_movie(self):
        with patch.object(WriteScopedRateThrottle, 'THROTTLE_RATES',
                          {'favorite': '2/min'}):
            created = self.client.post('/en/favorite/', {})
            added = self.client.post('/en/favorite_movie/', {
                'movie': self.movie.id
            })
            blocked = self.client.post('/en/favorite/', {})
            favorite_read = self.client.get('/en/favorite/')
            movies_read = self.client.get('/en/favorite_movie/')
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        self.assertEqual(added.status_code, status.HTTP_201_CREATED)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(favorite_read.status_code, status.HTTP_200_OK)
        self.assertEqual(movies_read.status_code, status.HTTP_200_OK)
        self.assertEqual(FavoriteMovie.objects.count(), 1)

    def test_profile_write_throttled_as_upload(self):
        with patch.object(WriteScopedRateThrottle, 'THROTTLE_RATES',
                          {'upload': '1/min'}):
            first = self.client.patch(f'/en/user/{self.user.id}/', {
                'first_name': 'Первый'
            })
            blocked = self.client.patch(f'/en/user/{self.user.id}/', {
                'first_name': 'Второй'
            })
            read = self.client.get(f'/en/user/{self.user.id}/')
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS)
        self.assertEqual(read.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Первый')

    def test_write_scopes_are_isolated(self):
        with patch.object(WriteScopedRateThrottle, 'THROTTLE_RATES',
                          {'rating': '1/min', 'history': '1/min'}):
            rated = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'stars': 9, 'text': 'Оценка'
            })
            rating_blocked = self.client.post('/en/rating/', {
                'movie': self.movie.id, 'stars': 8, 'text': 'Ещё оценка'
            })
            viewed = self.client.post('/en/history/', {'movie': self.movie.id})
        self.assertEqual(rated.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            rating_blocked.status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )
        self.assertEqual(viewed.status_code, status.HTTP_201_CREATED)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class UploadLimitsTest(APITestCase):
    """P1-8: ограничения размера, формата и разрешения загружаемых файлов."""

    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.media_override = override_settings(MEDIA_ROOT=self.media_root)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.user = Profile.objects.create_user(
            username='uploaduser', email='upload@test.com',
            password='uploadpass123'
        )
        self.staff = Profile.objects.create_user(
            username='uploadstaff', email='staffupload@test.com',
            password='staffpass123', is_staff=True
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм для загрузок', year=2023,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='upload.jpg'
        )
        self.user_refresh = RefreshToken.for_user(self.user)
        self.staff_refresh = RefreshToken.for_user(self.staff)

    def _auth(self, user):
        refresh = self.staff_refresh if user == self.staff else self.user_refresh
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}'
        )

    def _image_file(self, name='image.png', size=(10, 10), fmt='PNG',
                    content_type='image/png'):
        return make_image_upload(name, size, fmt, content_type)

    def test_avatar_valid_png_uploaded(self):
        self._auth(self.user)
        response = self.client.patch(
            f'/en/user/{self.user.id}/',
            {'avatar': self._image_file()}, format='multipart'
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue((self.user.avatar.name or '').startswith('user_avatar/'))

    def test_avatar_rejects_non_image(self):
        self._auth(self.user)
        fake = SimpleUploadedFile(
            'fake.png', b'not-an-image', content_type='image/png'
        )
        response = self.client.patch(
            f'/en/user/{self.user.id}/', {'avatar': fake}, format='multipart'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('avatar', response.data)
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_avatar_rejects_disallowed_format(self):
        self._auth(self.user)
        gif = self._image_file('anim.gif', fmt='GIF', content_type='image/gif')
        response = self.client.patch(
            f'/en/user/{self.user.id}/', {'avatar': gif}, format='multipart'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('avatar', response.data)
        self.assertIn('JPEG', str(response.data['avatar']))

    def test_avatar_rejects_extension_mismatch(self):
        self._auth(self.user)
        disguised = self._image_file(name='avatar.html')
        response = self.client.patch(
            f'/en/user/{self.user.id}/',
            {'avatar': disguised}, format='multipart'
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('avatar', response.data)
        self.assertIn('extension', str(response.data['avatar']).lower())
        self.user.refresh_from_db()
        self.assertFalse(self.user.avatar)

    def test_avatar_rejects_oversized_file(self):
        self._auth(self.user)
        with override_settings(MAX_IMAGE_UPLOAD_SIZE=10):
            response = self.client.patch(
                f'/en/user/{self.user.id}/',
                {'avatar': self._image_file()}, format='multipart'
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('avatar', response.data)
        self.assertIn('Размер', str(response.data['avatar']))

    def test_avatar_rejects_too_large_dimensions(self):
        self._auth(self.user)
        with override_settings(MAX_IMAGE_WIDTH=50, MAX_IMAGE_HEIGHT=50):
            response = self.client.patch(
                f'/en/user/{self.user.id}/',
                {'avatar': self._image_file(size=(51, 10))}, format='multipart'
            )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('avatar', response.data)
        self.assertIn('Разрешение', str(response.data['avatar']))

    def test_staff_can_upload_valid_moment(self):
        self._auth(self.staff)
        response = self.client.post('/en/moment/', {
            'movie': self.movie.id,
            'movie_moment': self._image_file('moment.png'),
        }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Moments.objects.count(), 1)

    def test_moment_rejects_disallowed_format(self):
        self._auth(self.staff)
        gif = self._image_file('moment.gif', fmt='GIF', content_type='image/gif')
        response = self.client.post('/en/moment/', {
            'movie': self.movie.id, 'movie_moment': gif,
        }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie_moment', response.data)
        self.assertEqual(Moments.objects.count(), 0)

    def test_director_image_rejects_disallowed_format(self):
        self._auth(self.staff)
        gif = self._image_file('director.gif', fmt='GIF', content_type='image/gif')
        response = self.client.post('/en/director/', {
            'director_name': 'Режиссёр',
            'director_bio': 'Биография',
            'director_birth_date': '1986-01-01',
            'director_image': gif,
        }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('director_image', response.data)
        self.assertEqual(Director.objects.count(), 0)

    def test_staff_can_upload_valid_video(self):
        self._auth(self.staff)
        video = SimpleUploadedFile(
            'clip.mp4', b'fake-mp4-content', content_type='video/mp4'
        )
        response = self.client.post('/en/movie_language/', {
            'movie': self.movie.id, 'language': 'ru', 'video': video,
        }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(MovieLanguage.objects.count(), 1)

    def test_video_rejects_bad_extension(self):
        self._auth(self.staff)
        video = SimpleUploadedFile(
            'clip.avi', b'fake-video-content', content_type='video/x-msvideo'
        )
        response = self.client.post('/en/movie_language/', {
            'movie': self.movie.id, 'language': 'ru', 'video': video,
        }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('video', response.data)
        self.assertIn('формат', str(response.data['video']))
        self.assertEqual(MovieLanguage.objects.count(), 0)

    def test_video_rejects_oversized_file(self):
        self._auth(self.staff)
        with override_settings(MAX_VIDEO_UPLOAD_SIZE=10):
            video = SimpleUploadedFile(
                'clip.mp4', b'0123456789abcdef', content_type='video/mp4'
            )
            response = self.client.post('/en/movie_language/', {
                'movie': self.movie.id, 'language': 'ru', 'video': video,
            }, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('video', response.data)
        self.assertIn('Размер', str(response.data['video']))
        self.assertEqual(MovieLanguage.objects.count(), 0)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class HistoryAPITest(APITestCase):
    """Тесты API истории просмотров"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='historyuser', password='history123'
        )
        self.movie = Movie.objects.create(
            movie_name='Просмотренный фильм', year=2021,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='hist.jpg'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

    def test_create_history(self):
        response = self.client.post('/en/history/', {
            'user': self.user.id,
            'movie': self.movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_history_only_own(self):
        other_user = Profile.objects.create_user(
            username='other2', password='other2123'
        )
        History.objects.create(user=other_user, movie=self.movie)
        response = self.client.get('/en/history/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data['results']), 0)

    def test_history_keeps_multiple_movies(self):
        second_movie = Movie.objects.create(
            movie_name='Второй фильм', year=2020,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='second.jpg'
        )
        first = self.client.post('/en/history/', {'movie': self.movie.id})
        second = self.client.post('/en/history/', {'movie': second_movie.id})
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(second.status_code, status.HTTP_201_CREATED)
        response = self.client.get('/en/history/')
        self.assertEqual(len(response.data['results']), 2)

    def test_history_has_user_viewed_index(self):
        with connection.cursor() as cursor:
            constraints = connection.introspection.get_constraints(
                cursor, History._meta.db_table
            )
        self.assertIn('history_user_viewed_idx', constraints)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ProfileAPITest(APITestCase):
    """Тесты API профиля"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='profileuser', password='profile123',
            first_name='Тест', last_name='Юзер'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

    def test_get_own_profile(self):
        response = self.client.get(f'/en/user/{self.user.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['username'], 'profileuser')

    def test_update_own_profile(self):
        response = self.client.patch(f'/en/user/{self.user.id}/', {
            'first_name': 'Обновлённый'
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, 'Обновлённый')

    def test_can_update_own_email(self):
        response = self.client.patch(f'/en/user/{self.user.id}/', {
            'email': 'profile@test.com'
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, 'profile@test.com')

    def test_cannot_update_email_to_existing(self):
        Profile.objects.create_user(
            username='otheruser', email='busy@test.com', password='pass123'
        )
        response = self.client.patch(f'/en/user/{self.user.id}/', {
            'email': 'BUSY@test.com'
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('email', response.data)
        self.user.refresh_from_db()
        self.assertEqual(self.user.email, '')

    def test_profile_uses_date_joined_without_duplicate(self):
        field_names = {field.name for field in Profile._meta.get_fields()}
        self.assertIn('date_joined', field_names)
        self.assertNotIn('data_registered', field_names)

        response = self.client.get(f'/en/user/{self.user.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('date_joined', response.data)
        self.assertNotIn('data_registered', response.data)

        old_date_joined = self.user.date_joined
        response = self.client.patch(f'/en/user/{self.user.id}/', {
            'date_joined': '2000-01-01T00:00:00Z',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.date_joined, old_date_joined)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class DirectorActorGenreAPITest(APITestCase):
    """Тесты API справочников"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='creator', password='creator123', is_staff=True
        )
        self.refresh = RefreshToken.for_user(self.user)

    def test_director_create_authenticated(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/director/', {
            'director_name': 'Новый режиссёр',
            'director_bio': 'Биография',
            'director_birth_date': '1986-01-01'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_director_create_unauthenticated(self):
        response = self.client.post('/en/director/', {
            'director_name': 'Режиссёр',
            'director_bio': 'Био',
            'director_birth_date': '1986-01-01'
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_director_list(self):
        Director.objects.create(
            director_name='Тест', director_bio='Био',
            director_birth_date=date(1995, 1, 1),
        )
        response = self.client.get('/en/director/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_actor_create_authenticated(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/actor/', {
            'actor_name': 'Новый актёр',
            'actor_bio': 'Биография',
            'actor_birth_date': '1991-01-01'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_genre_create_authenticated(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/genre/', {
            'genre_name': 'Новый жанр'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_non_staff_cannot_create_catalog(self):
        user = Profile.objects.create_user(
            username='plain', password='plain123'
        )
        refresh = RefreshToken.for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}')

        director = self.client.post('/en/director/', {
            'director_name': 'Чужой', 'director_bio': 'Био',
            'director_birth_date': '1995-01-01',
        })
        actor = self.client.post('/en/actor/', {
            'actor_name': 'Чужой', 'actor_bio': 'Био',
            'actor_birth_date': '1995-01-01',
        })
        genre = self.client.post('/en/genre/', {'genre_name': 'Чужой'})

        self.assertEqual(director.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(actor.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(genre.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_can_create_movie_language_and_moment(self):
        movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

        language = self.client.post('/en/movie_language/', {
            'movie': movie.id, 'language': 'ru'
        })
        media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media_root, ignore_errors=True)
        with override_settings(MEDIA_ROOT=media_root):
            moment = self.client.post('/en/moment/', {
                'movie': movie.id,
                'movie_moment': make_image_upload('moment.png'),
            }, format='multipart')

        self.assertEqual(language.status_code, status.HTTP_201_CREATED)
        self.assertEqual(moment.status_code, status.HTTP_201_CREATED)

    def test_movie_language_choices_and_uniqueness(self):
        movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        other_movie = Movie.objects.create(
            movie_name='Другой фильм', year=2023,
            movie_time=80, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='m2.jpg'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

        first = self.client.post('/en/movie_language/', {
            'movie': movie.id, 'language': 'ru'
        })
        duplicate = self.client.post('/en/movie_language/', {
            'movie': movie.id, 'language': 'ru'
        })
        invalid = self.client.post('/en/movie_language/', {
            'movie': movie.id, 'language': 'de'
        })
        other = self.client.post('/en/movie_language/', {
            'movie': other_movie.id, 'language': 'ru'
        })

        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(duplicate.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(
            duplicate.data['language'][0],
            'Для этого фильма этот язык уже указан.',
        )
        self.assertEqual(invalid.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('language', invalid.data)
        self.assertEqual(other.status_code, status.HTTP_201_CREATED)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                MovieLanguage.objects.create(movie=movie, language='ru')

    def test_moment_requires_image(self):
        movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/moment/', {'movie': movie.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('movie_moment', response.data)


# ==================== ТЕСТЫ БЕЗОПАСНОСТИ ====================

@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ProContentTest(APITestCase):
    """Pro/Simple ограничение контента: pro-фильмы видят только Pro-пользователи"""

    def setUp(self):
        self.simple_user = Profile.objects.create_user(
            username='simple', password='simple123', status='simple'
        )
        self.pro_user = Profile.objects.create_user(
            username='pro', password='pro123', status='pro'
        )
        self.simple_refresh = RefreshToken.for_user(self.simple_user)
        self.pro_refresh = RefreshToken.for_user(self.pro_user)
        self.simple_movie = Movie.objects.create(
            movie_name='Простой фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Про фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='pro.jpg', status_movie='pro'
        )

    def test_anonymous_list_hides_pro(self):
        response = self.client.get('/en/movie/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [m['movie_name'] for m in response.data['results']]
        self.assertIn('Простой фильм', names)
        self.assertNotIn('Про фильм', names)

    def test_simple_user_list_hides_pro(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}')
        response = self.client.get('/en/movie/')
        names = [m['movie_name'] for m in response.data['results']]
        self.assertNotIn('Про фильм', names)

    def test_pro_user_list_sees_all(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}')
        response = self.client.get('/en/movie/')
        names = [m['movie_name'] for m in response.data['results']]
        self.assertIn('Простой фильм', names)
        self.assertIn('Про фильм', names)

    def test_anonymous_pro_detail_forbidden(self):
        response = self.client.get(f'/en/movie/{self.pro_movie.id}/')
        self.assertIn(response.status_code, (status.HTTP_401_UNAUTHORIZED, status.HTTP_403_FORBIDDEN))

    def test_simple_user_pro_detail_forbidden(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}')
        response = self.client.get(f'/en/movie/{self.pro_movie.id}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pro_user_pro_detail_ok(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}')
        response = self.client.get(f'/en/movie/{self.pro_movie.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_anonymous_simple_detail_ok(self):
        response = self.client.get(f'/en/movie/{self.simple_movie.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ProContentLeakTest(APITestCase):
    """Pro-контент не утекает через вспомогательные endpoint'ы (P0-2)"""

    def setUp(self):
        self.simple_user = Profile.objects.create_user(
            username='leak_simple', password='simple123', status='simple'
        )
        self.pro_user = Profile.objects.create_user(
            username='leak_pro', password='pro123', status='pro'
        )
        self.staff_user = Profile.objects.create_user(
            username='leak_staff', password='staff123', is_staff=True
        )
        self.simple_refresh = RefreshToken.for_user(self.simple_user)
        self.pro_refresh = RefreshToken.for_user(self.pro_user)
        self.staff_refresh = RefreshToken.for_user(self.staff_user)
        self.country = Country.objects.create(country_name='Тестовая страна')
        self.simple_movie = Movie.objects.create(
            movie_name='Доступный фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Закрытый фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='pro.jpg', status_movie='pro'
        )
        self.simple_movie.country.add(self.country)
        self.pro_movie.country.add(self.country)
        self.simple_language = MovieLanguage.objects.create(
            movie=self.simple_movie, language='ru'
        )
        self.pro_language = MovieLanguage.objects.create(
            movie=self.pro_movie, language='ru'
        )
        self.simple_moment = Moments.objects.create(
            movie=self.simple_movie, movie_moment='movie_moment/simple.jpg'
        )
        self.pro_moment = Moments.objects.create(
            movie=self.pro_movie, movie_moment='movie_moment/pro.jpg'
        )

    def test_movie_language_hides_pro(self):
        response = self.client.get('/en/movie_language/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_language.id, ids)
        self.assertNotIn(self.pro_language.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get('/en/movie_language/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_language.id, ids)
        self.assertNotIn(self.pro_language.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/movie_language/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_language.id, ids)
        self.assertIn(self.pro_language.id, ids)

    def test_moment_hides_pro(self):
        response = self.client.get('/en/moment/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_moment.id, ids)
        self.assertNotIn(self.pro_moment.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get('/en/moment/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_moment.id, ids)
        self.assertNotIn(self.pro_moment.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/moment/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.simple_moment.id, ids)
        self.assertIn(self.pro_moment.id, ids)

    def test_country_detail_hides_pro(self):
        response = self.client.get(f'/en/country/{self.country.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        names = [movie['movie_name'] for movie in response.data['countries']['results']]
        self.assertIn('Доступный фильм', names)
        self.assertNotIn('Закрытый фильм', names)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get(f'/en/country/{self.country.id}/')
        names = [movie['movie_name'] for movie in response.data['countries']['results']]
        self.assertIn('Доступный фильм', names)
        self.assertNotIn('Закрытый фильм', names)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get(f'/en/country/{self.country.id}/')
        names = [movie['movie_name'] for movie in response.data['countries']['results']]
        self.assertIn('Доступный фильм', names)
        self.assertIn('Закрытый фильм', names)

    def test_history_hides_pro_from_simple(self):
        History.objects.create(user=self.simple_user, movie=self.simple_movie)
        History.objects.create(user=self.simple_user, movie=self.pro_movie)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get('/en/history/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        items = response.data['results']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['movie'], self.simple_movie.id)
        self.assertEqual(items[0]['movie_detail']['id'], self.simple_movie.id)

    def test_history_rejects_pro_for_simple(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.post('/en/history/', {'movie': self.pro_movie.id})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(History.objects.filter(
            user=self.simple_user, movie=self.pro_movie
        ).exists())

        response = self.client.post('/en/history/', {'movie': self.simple_movie.id})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.post('/en/history/', {'movie': self.pro_movie.id})
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_rating_hides_pro_from_simple(self):
        simple_rating = Rating.objects.create(
            user=self.simple_user, movie=self.simple_movie, stars=8, text='Простой'
        )
        pro_rating = Rating.objects.create(
            user=self.pro_user, movie=self.pro_movie, stars=9, text='Pro'
        )

        response = self.client.get('/en/rating/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(simple_rating.id, ids)
        self.assertNotIn(pro_rating.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get('/en/rating/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(simple_rating.id, ids)
        self.assertNotIn(pro_rating.id, ids)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/rating/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(simple_rating.id, ids)
        self.assertIn(pro_rating.id, ids)

    def test_rating_rejects_pro_for_simple(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.post('/en/rating/', {
            'movie': self.pro_movie.id, 'stars': 10, 'text': 'Хочу Pro'
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Rating.objects.filter(
            user=self.simple_user, movie=self.pro_movie
        ).exists())

        response = self.client.post('/en/rating/', {
            'movie': self.simple_movie.id, 'stars': 8, 'text': 'Норм'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        simple_rating_id = response.data['id']

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.post('/en/rating/', {
            'movie': self.pro_movie.id, 'stars': 9, 'text': 'Pro'
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        pro_rating_id = response.data['id']

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        reply = self.client.post('/en/rating/', {
            'movie': self.pro_movie.id, 'parent': pro_rating_id,
            'stars': 5, 'text': 'Ответ на Pro'
        })
        self.assertEqual(reply.status_code, status.HTTP_400_BAD_REQUEST)
        simple_reply = self.client.post('/en/rating/', {
            'movie': self.simple_movie.id, 'parent': simple_rating_id,
            'stars': 5, 'text': 'Ответ'
        })
        self.assertEqual(simple_reply.status_code, status.HTTP_201_CREATED)

    def test_favorite_movie_hides_pro_from_simple(self):
        simple_favorite = Favorite.objects.create(user=self.simple_user)
        pro_favorite = Favorite.objects.create(user=self.pro_user)
        simple_fav_movie = FavoriteMovie.objects.create(
            favorite=simple_favorite, movie=self.simple_movie
        )
        pro_fav_movie = FavoriteMovie.objects.create(
            favorite=pro_favorite, movie=self.pro_movie
        )
        legacy_pro_fav = FavoriteMovie.objects.create(
            favorite=simple_favorite, movie=self.pro_movie
        )

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get('/en/favorite_movie/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(simple_fav_movie.id, ids)
        self.assertNotIn(pro_fav_movie.id, ids)
        self.assertNotIn(legacy_pro_fav.id, ids)

        response = self.client.patch(
            f'/en/favorite_movie/{legacy_pro_fav.id}/',
            {'movie': self.simple_movie.id}
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/favorite_movie/')
        ids = [item['id'] for item in response.data['results']]
        self.assertNotIn(simple_fav_movie.id, ids)
        self.assertIn(pro_fav_movie.id, ids)

    def test_favorite_movie_rejects_pro_for_simple(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.post('/en/favorite_movie/', {
            'movie': self.pro_movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(FavoriteMovie.objects.filter(
            favorite__user=self.simple_user, movie=self.pro_movie
        ).exists())

        response = self.client.post('/en/favorite_movie/', {
            'movie': self.simple_movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.post('/en/favorite_movie/', {
            'movie': self.pro_movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_staff_sees_pro_in_catalog_and_detail(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.staff_refresh.access_token}'
        )
        response = self.client.get('/en/movie/')
        names = [movie['movie_name'] for movie in response.data['results']]
        self.assertIn('Закрытый фильм', names)

        response = self.client.get(f'/en/movie/{self.pro_movie.id}/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        response = self.client.get('/en/movie_language/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.pro_language.id, ids)

        response = self.client.get('/en/moment/')
        ids = [item['id'] for item in response.data['results']]
        self.assertIn(self.pro_moment.id, ids)

        response = self.client.get(f'/en/country/{self.country.id}/')
        names = [movie['movie_name'] for movie in response.data['countries']['results']]
        self.assertIn('Закрытый фильм', names)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RatingOwnershipTest(APITestCase):
    """Пользователь может менять/удалять только свои отзывы"""

    def setUp(self):
        self.user_a = Profile.objects.create_user(username='aa', password='aaa123')
        self.user_b = Profile.objects.create_user(username='bb', password='bbb123')
        self.movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        self.rating = Rating.objects.create(
            user=self.user_a, movie=self.movie, stars=8, text='Отзыв A'
        )
        self.refresh_b = RefreshToken.for_user(self.user_b)

    def test_cannot_update_others_rating(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh_b.access_token}')
        response = self.client.patch(f'/en/rating/{self.rating.id}/', {'text': 'Хакнул'})
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_cannot_delete_others_rating(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh_b.access_token}')
        response = self.client.delete(f'/en/rating/{self.rating.id}/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertTrue(Rating.objects.filter(id=self.rating.id).exists())

    def test_owner_can_update_own_rating(self):
        refresh_a = RefreshToken.for_user(self.user_a)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {refresh_a.access_token}')
        response = self.client.patch(f'/en/rating/{self.rating.id}/', {'text': 'Обновил'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.rating.refresh_from_db()
        self.assertEqual(self.rating.text, 'Обновил')


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ProfileStatusTest(APITestCase):
    """Пользователь не может сам повысить себе статус до pro"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='upgrader', password='upgrade123'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

    def test_cannot_self_upgrade_to_pro(self):
        response = self.client.patch(f'/en/user/{self.user.id}/', {'status': 'pro'})
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.status, 'simple')


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class FavoriteOwnershipTest(APITestCase):
    """Фильмы нельзя добавить в чужое избранное"""

    def setUp(self):
        self.user_a = Profile.objects.create_user(username='fa', password='faa123')
        self.user_b = Profile.objects.create_user(username='fb', password='fbb123')
        self.movie = Movie.objects.create(
            movie_name='Фильм', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        self.fav_b = Favorite.objects.create(user=self.user_b)
        self.refresh_a = RefreshToken.for_user(self.user_a)
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh_a.access_token}')

    def test_favorite_movie_bound_to_own_favorite(self):
        response = self.client.post('/en/favorite_movie/', {
            'favorite': self.fav_b.id,
            'movie': self.movie.id
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        fav_movie = FavoriteMovie.objects.get()
        self.assertEqual(fav_movie.favorite.user, self.user_a)

    def test_cannot_reassign_favorite(self):
        own_fav = Favorite.objects.create(user=self.user_a)
        fav_movie = FavoriteMovie.objects.create(favorite=own_fav, movie=self.movie)
        response = self.client.patch(f'/en/favorite_movie/{fav_movie.id}/', {
            'favorite': self.fav_b.id
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fav_movie.refresh_from_db()
        self.assertEqual(fav_movie.favorite.user, self.user_a)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class PasswordValidationTest(APITestCase):
    """Слабые пароли отклоняются при регистрации"""

    def test_weak_password_rejected(self):
        response = self.client.post('/en/register/', {
            'username': 'weakuser',
            'email': 'weak@test.com',
            'password': '123',
            'first_name': 'Слабый',
            'last_name': 'Пароль',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Profile.objects.filter(username='weakuser').exists())


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class YearFilterTest(APITestCase):
    """Фильтры по целочисленному году"""

    def setUp(self):
        self.movie_2020 = Movie.objects.create(
            movie_name='Фильм 2020', year=2020,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m2020.jpg', status_movie='simple'
        )
        self.movie_2022 = Movie.objects.create(
            movie_name='Фильм 2022', year=2022,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m2022.jpg', status_movie='simple'
        )

    def test_year_gt(self):
        response = self.client.get('/en/movie/?year__gt=2020')
        names = [m['movie_name'] for m in response.data['results']]
        self.assertNotIn('Фильм 2020', names)
        self.assertIn('Фильм 2022', names)

    def test_year_exact(self):
        response = self.client.get('/en/movie/?year_exact=2020')
        names = [m['movie_name'] for m in response.data['results']]
        self.assertEqual(names, ['Фильм 2020'])

    def test_year_lt(self):
        response = self.client.get('/en/movie/?year__lt=2021')
        names = [m['movie_name'] for m in response.data['results']]
        self.assertIn('Фильм 2020', names)
        self.assertNotIn('Фильм 2022', names)

    def test_year_returns_integer_in_list_and_detail(self):
        response = self.client.get('/en/movie/')
        item = next(
            movie for movie in response.data['results']
            if movie['id'] == self.movie_2020.id
        )
        self.assertEqual(item['year'], 2020)
        self.assertIsInstance(item['year'], int)

        response = self.client.get(f'/en/movie/{self.movie_2020.id}/')
        self.assertEqual(response.data['year'], 2020)
        self.assertIsInstance(response.data['year'], int)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class AgeComputationTest(APITestCase):
    """Возраст режиссёров и актёров вычисляется из даты рождения"""

    def setUp(self):
        self.staff = Profile.objects.create_user(
            username='ageadmin', password='agepass123', is_staff=True
        )
        self.refresh = RefreshToken.for_user(self.staff)

    def _auth(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}'
        )

    def test_calculate_age_handles_birthday_and_leap_day(self):
        self.assertEqual(
            calculate_age(date(2000, 6, 15), today=date(2026, 6, 14)), 25
        )
        self.assertEqual(
            calculate_age(date(2000, 6, 15), today=date(2026, 6, 15)), 26
        )
        self.assertEqual(
            calculate_age(date(2000, 2, 29), today=date(2026, 2, 28)), 25
        )
        self.assertEqual(
            calculate_age(date(2000, 2, 29), today=date(2026, 3, 1)), 26
        )

    def test_director_create_uses_birth_date_and_returns_age(self):
        self._auth()
        birth_date = date(1986, 1, 1)
        response = self.client.post('/en/director/', {
            'director_name': 'Режиссёр',
            'director_bio': 'Биография',
            'director_birth_date': birth_date.isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['director_birth_date'], '1986-01-01')
        self.assertEqual(
            response.data['director_age'], calculate_age(birth_date)
        )
        self.assertEqual(
            Director.objects.get(pk=response.data['id']).director_birth_date,
            birth_date,
        )

    def test_actor_age_is_read_only_and_computed(self):
        self._auth()
        birth_date = date(1991, 1, 1)
        response = self.client.post('/en/actor/', {
            'actor_name': 'Актёр',
            'actor_bio': 'Биография',
            'actor_birth_date': birth_date.isoformat(),
            'actor_age': 999,
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['actor_age'], calculate_age(birth_date))

    def test_future_birth_date_is_rejected(self):
        self._auth()
        tomorrow = timezone.localdate() + timedelta(days=1)
        response = self.client.post('/en/director/', {
            'director_name': 'Будущий',
            'director_bio': 'Биография',
            'director_birth_date': tomorrow.isoformat(),
        }, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('director_birth_date', response.data)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ActorAgeFilterTest(APITestCase):
    """Фильтры по вычисляемому возрасту актёров"""

    def setUp(self):
        today = timezone.localdate()
        self.actor_25 = Actor.objects.create(
            actor_name='25 лет', actor_bio='Био',
            actor_birth_date=date(today.year - 25, 1, 1),
        )
        self.actor_30 = Actor.objects.create(
            actor_name='30 лет', actor_bio='Био',
            actor_birth_date=date(today.year - 30, 1, 1),
        )
        self.actor_40 = Actor.objects.create(
            actor_name='40 лет', actor_bio='Био',
            actor_birth_date=date(today.year - 40, 1, 1),
        )

    def _names(self, query):
        response = self.client.get(f'/en/actor/?{query}')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        return [actor['actor_name'] for actor in response.data['results']]

    def test_age_range_and_exact(self):
        self.assertEqual(
            set(self._names('age_gte=30&age_lte=35')), {'30 лет'}
        )
        self.assertEqual(
            set(self._names('age_gte=30')), {'30 лет', '40 лет'}
        )
        self.assertEqual(
            set(self._names('age_lte=30')), {'25 лет', '30 лет'}
        )
        self.assertEqual(set(self._names('actor_age=30')), {'30 лет'})

    def test_age_filter_on_leap_day_boundary(self):
        Actor.objects.all().delete()
        Actor.objects.create(
            actor_name='Родился 29 февраля', actor_bio='Био',
            actor_birth_date=date(2000, 2, 29),
        )
        Actor.objects.create(
            actor_name='Родился 1 марта', actor_bio='Био',
            actor_birth_date=date(2000, 3, 1),
        )
        with patch(
            'movie.filter.timezone.localdate', return_value=date(2024, 2, 29)
        ):
            self.assertEqual(
                set(self._names('age_gte=24')), {'Родился 29 февраля'}
            )
            self.assertEqual(
                set(self._names('age_lte=23')), {'Родился 1 марта'}
            )


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class TokenRefreshTest(APITestCase):
    """Обновление access-токена по refresh-токену"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='refreshuser', password='refreshpass123'
        )
        self.refresh = RefreshToken.for_user(self.user)

    def test_refresh_returns_new_access(self):
        response = self.client.post('/en/token/refresh/', {
            'refresh': str(self.refresh)
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('access', response.data)
        self.assertTrue(response.data['access'])

    def test_refresh_with_invalid_token_rejected(self):
        response = self.client.post('/en/token/refresh/', {
            'refresh': 'invalid_token'
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_without_token_rejected(self):
        response = self.client.post('/en/token/refresh/', {})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_blacklisted_refresh_rejected(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}'
        )
        logout = self.client.post('/en/logout/', {
            'refresh': str(self.refresh)
        })
        self.assertEqual(logout.status_code, status.HTTP_200_OK)

        self.client.credentials()
        response = self.client.post('/en/token/refresh/', {
            'refresh': str(self.refresh)
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class SocialTokenTest(APITestCase):
    """P1-2: обмен Django-сессии после OAuth (allauth) на JWT"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='socialuser', password='socialpass123',
            email='social@test.com'
        )

    def test_social_token_requires_authentication(self):
        response = self.client.post('/en/token/social/')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_social_token_returns_jwt_for_session_user(self):
        self.client.force_login(self.user)
        response = self.client.post('/en/token/social/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data['user']['username'], 'socialuser')
        self.assertEqual(response.data['user']['email'], 'social@test.com')
        self.assertIn('access', response.data)
        self.assertIn('refresh', response.data)

    def test_social_token_access_and_refresh_work(self):
        self.client.force_login(self.user)
        response = self.client.post('/en/token/social/')
        access = response.data['access']
        refresh = response.data['refresh']

        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {access}')
        profile = self.client.get(f'/en/user/{self.user.id}/')
        self.assertEqual(profile.status_code, status.HTTP_200_OK)

        self.client.credentials()
        refreshed = self.client.post('/en/token/refresh/', {'refresh': refresh})
        self.assertEqual(refreshed.status_code, status.HTTP_200_OK)
        self.assertIn('access', refreshed.data)

    def test_social_token_enforces_csrf_for_session(self):
        client = APIClient(enforce_csrf_checks=True)
        client.force_login(self.user)
        response = client.post('/en/token/social/')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class PasswordChangeTest(APITestCase):
    """P1-3: смена пароля через JSON API"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='changepass', password='oldpass12345',
            email='changepass@test.com'
        )
        self.refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}'
        )

    def test_change_requires_authentication(self):
        self.client.credentials()
        response = self.client.post('/en/password/change/', {
            'old_password': 'oldpass12345',
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_change_password_success_and_revokes_tokens(self):
        response = self.client.post('/en/password/change/', {
            'old_password': 'oldpass12345',
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('newpass12345'))
        self.assertFalse(self.user.check_password('oldpass12345'))

        self.client.credentials()
        refresh_response = self.client.post('/en/token/refresh/', {
            'refresh': str(self.refresh)
        })
        self.assertEqual(refresh_response.status_code,
                         status.HTTP_401_UNAUTHORIZED)

    def test_change_with_wrong_old_password_rejected(self):
        response = self.client.post('/en/password/change/', {
            'old_password': 'wrongpass123',
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('oldpass12345'))

    def test_change_with_weak_new_password_rejected(self):
        response = self.client.post('/en/password/change/', {
            'old_password': 'oldpass12345',
            'new_password': '123',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('oldpass12345'))

    def test_change_with_same_password_rejected(self):
        response = self.client.post('/en/password/change/', {
            'old_password': 'oldpass12345',
            'new_password': 'oldpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)


@override_settings(
    ROOT_URLCONF=ROOT_URLCONF,
    EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend',
)
class PasswordResetTest(APITestCase):
    """P1-3: сброс пароля через JSON API (uid + token из письма)"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='resetpass', password='oldpass12345',
            email='resetpass@test.com'
        )

    def _request_reset(self, email='resetpass@test.com'):
        return self.client.post('/en/password/reset/', {'email': email})

    def _extract_credentials(self):
        self.assertEqual(len(mail.outbox), 1)
        body = str(mail.outbox[0].body)
        uid_match = re.search(r'uid: (\S+)', body)
        token_match = re.search(r'token: (\S+)', body)
        assert uid_match is not None
        assert token_match is not None
        return uid_match.group(1), token_match.group(1)

    def test_reset_request_sends_email(self):
        response = self._request_reset()
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['resetpass@test.com'])
        self.assertIn('uid:', mail.outbox[0].body)
        self.assertIn('token:', mail.outbox[0].body)

    def test_reset_request_unknown_email_same_response(self):
        response = self._request_reset('nobody@test.com')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 0)

    def test_reset_flow_changes_password_and_revokes_tokens(self):
        reset_refresh = RefreshToken.for_user(self.user)
        self._request_reset()
        uid, token = self._extract_credentials()
        response = self.client.post('/en/password/reset/confirm/', {
            'uid': uid,
            'token': token,
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('newpass12345'))

        refresh_response = self.client.post('/en/token/refresh/', {
            'refresh': str(reset_refresh)
        })
        self.assertEqual(refresh_response.status_code,
                         status.HTTP_401_UNAUTHORIZED)

        reused = self.client.post('/en/password/reset/confirm/', {
            'uid': uid,
            'token': token,
            'new_password': 'anotherpass12345',
        })
        self.assertEqual(reused.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_confirm_invalid_token_rejected(self):
        self._request_reset()
        uid, _ = self._extract_credentials()
        response = self.client.post('/en/password/reset/confirm/', {
            'uid': uid,
            'token': 'invalid-token',
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('oldpass12345'))

    def test_reset_confirm_invalid_uid_rejected(self):
        self._request_reset()
        _, token = self._extract_credentials()
        response = self.client.post('/en/password/reset/confirm/', {
            'uid': 'invalid-uid',
            'token': token,
            'new_password': 'newpass12345',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reset_confirm_weak_password_rejected(self):
        self._request_reset()
        uid, token = self._extract_credentials()
        response = self.client.post('/en/password/reset/confirm/', {
            'uid': uid,
            'token': token,
            'new_password': '123',
        })
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password('oldpass12345'))


class SettingsFailFastTest(SimpleTestCase):
    """P1-9: production fail-fast при не настроенной отправке email."""

    SMTP = 'django.core.mail.backends.smtp.EmailBackend'

    def _load_settings(self, **overrides):
        env = os.environ.copy()
        for key in list(env):
            if key.startswith('EMAIL_') or key == 'DEFAULT_FROM_EMAIL':
                env.pop(key)
        env.update({
            'SECRET_KEY': 'test-secret-key-for-local-run-only-0123456789abcdefghijklmnop',
            'DEBUG': 'False',
            'ALLOWED_HOSTS': 'example.com',
            'REDIS_URL': 'redis://127.0.0.1:6379/1',
            'PYTHONUTF8': '1',
            'PYTHONIOENCODING': 'utf-8',
        })
        env.update(overrides)
        for key, value in list(env.items()):
            if value is None:
                env.pop(key)
        return subprocess.run(
            [
                sys.executable, '-c',
                'import my_project.settings as s; '
                'print("SETTINGS_OK", s.EMAIL_BACKEND)',
            ],
            cwd=str(django_settings.BASE_DIR),
            env=env,
            capture_output=True,
        )

    def _stderr(self, result):
        return result.stderr.decode('utf-8', errors='replace')

    def test_production_requires_email_backend(self):
        result = self._load_settings()
        self.assertNotEqual(result.returncode, 0)
        stderr = self._stderr(result)
        self.assertIn('ImproperlyConfigured', stderr)
        self.assertIn('EMAIL_BACKEND', stderr)

    def test_production_rejects_development_email_backends(self):
        for backend in (
            'django.core.mail.backends.console.EmailBackend',
            'django.core.mail.backends.locmem.EmailBackend',
            'django.core.mail.backends.filebased.EmailBackend',
            'django.core.mail.backends.dummy.EmailBackend',
        ):
            with self.subTest(backend=backend):
                result = self._load_settings(
                    EMAIL_BACKEND=backend,
                    EMAIL_HOST='smtp.example.com',
                    DEFAULT_FROM_EMAIL='noreply@example.com',
                )
                self.assertNotEqual(result.returncode, 0)
                stderr = self._stderr(result)
                self.assertIn('ImproperlyConfigured', stderr)
                self.assertIn('EMAIL_BACKEND', stderr)

    def test_production_smtp_requires_host(self):
        result = self._load_settings(
            EMAIL_BACKEND=self.SMTP,
            DEFAULT_FROM_EMAIL='noreply@example.com',
        )
        self.assertNotEqual(result.returncode, 0)
        stderr = self._stderr(result)
        self.assertIn('ImproperlyConfigured', stderr)
        self.assertIn('EMAIL_HOST', stderr)

    def test_production_smtp_requires_from_email(self):
        result = self._load_settings(
            EMAIL_BACKEND=self.SMTP,
            EMAIL_HOST='smtp.example.com',
        )
        self.assertNotEqual(result.returncode, 0)
        stderr = self._stderr(result)
        self.assertIn('ImproperlyConfigured', stderr)
        self.assertIn('DEFAULT_FROM_EMAIL', stderr)

    def test_production_accepts_configured_smtp(self):
        result = self._load_settings(
            EMAIL_BACKEND=self.SMTP,
            EMAIL_HOST='smtp.example.com',
            EMAIL_PORT='587',
            EMAIL_HOST_USER='mailer',
            EMAIL_HOST_PASSWORD='secret',
            EMAIL_USE_TLS='True',
            DEFAULT_FROM_EMAIL='noreply@example.com',
        )
        self.assertEqual(result.returncode, 0, self._stderr(result))
        self.assertIn(b'SETTINGS_OK', result.stdout)
        self.assertIn(self.SMTP.encode(), result.stdout)

    def test_development_defaults_to_console(self):
        result = self._load_settings(DEBUG='True', REDIS_URL=None)
        self.assertEqual(result.returncode, 0, self._stderr(result))
        self.assertIn(
            b'django.core.mail.backends.console.EmailBackend', result.stdout
        )


class SecuritySettingsTest(SimpleTestCase):
    """P2-7: CORS/CSRF/proxy настраиваются безопасно для production."""

    def _load_settings(self, **overrides):
        env = os.environ.copy()
        for key in (
            'CORS_ALLOWED_ORIGINS',
            'CORS_ALLOW_CREDENTIALS',
            'CSRF_TRUSTED_ORIGINS',
            'USE_X_FORWARDED_PROTO',
        ):
            env.pop(key, None)
        env.update({
            'SECRET_KEY': 'test-secret-key-for-local-run-only-0123456789abcdefghijklmnop',
            'DEBUG': 'False',
            'ALLOWED_HOSTS': 'example.com',
            'REDIS_URL': 'redis://127.0.0.1:6379/1',
            'EMAIL_BACKEND': 'django.core.mail.backends.smtp.EmailBackend',
            'EMAIL_HOST': 'smtp.example.com',
            'DEFAULT_FROM_EMAIL': 'noreply@example.com',
            'PYTHONUTF8': '1',
            'PYTHONIOENCODING': 'utf-8',
        })
        env.update(overrides)
        for key, value in list(env.items()):
            if value is None:
                env.pop(key)
        script = (
            'import json, my_project.settings as s\n'
            'print("SETTINGS_OK", json.dumps({\n'
            '    "cors": s.CORS_ALLOWED_ORIGINS,\n'
            '    "csrf": s.CSRF_TRUSTED_ORIGINS,\n'
            '    "proxy": getattr(s, "SECURE_PROXY_SSL_HEADER", None),\n'
            '}))\n'
        )
        result = subprocess.run(
            [sys.executable, '-c', script],
            cwd=str(django_settings.BASE_DIR),
            env=env,
            capture_output=True,
        )
        self.assertEqual(
            result.returncode, 0,
            result.stderr.decode('utf-8', errors='replace'),
        )
        marker = b'SETTINGS_OK '
        self.assertIn(marker, result.stdout)
        return json.loads(result.stdout.split(marker, 1)[1].decode('utf-8'))

    def test_production_defaults_have_no_dev_cors_and_no_proxy_trust(self):
        data = self._load_settings()
        self.assertEqual(data['cors'], [])
        self.assertEqual(data['csrf'], [])
        self.assertIsNone(data['proxy'])

    def test_production_uses_explicit_cors_csrf_and_proxy_env(self):
        data = self._load_settings(
            CORS_ALLOWED_ORIGINS='https://app.example.com, https://admin.example.com',
            CSRF_TRUSTED_ORIGINS='https://example.com,https://www.example.com',
            USE_X_FORWARDED_PROTO='True',
        )
        self.assertEqual(
            data['cors'],
            ['https://app.example.com', 'https://admin.example.com'],
        )
        self.assertEqual(
            data['csrf'],
            ['https://example.com', 'https://www.example.com'],
        )
        self.assertEqual(data['proxy'], ['HTTP_X_FORWARDED_PROTO', 'https'])

    def test_development_keeps_dev_cors_origins_without_proxy_trust(self):
        data = self._load_settings(DEBUG='True')
        self.assertIn('http://localhost:5173', data['cors'])
        self.assertIn('http://127.0.0.1:5173', data['cors'])
        self.assertEqual(data['csrf'], [])
        self.assertIsNone(data['proxy'])


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class ProtectedMediaTest(APITestCase):
    """P0-3: Pro-видео и кадры доступны только по signed URL или Pro/staff."""

    def setUp(self):
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, ignore_errors=True)
        self.media_override = override_settings(MEDIA_ROOT=self.media_root)
        self.media_override.enable()
        self.addCleanup(self.media_override.disable)

        self.simple_user = Profile.objects.create_user(
            username='media_simple', password='simple123', status='simple'
        )
        self.pro_user = Profile.objects.create_user(
            username='media_pro', password='pro123', status='pro'
        )
        self.staff_user = Profile.objects.create_user(
            username='media_staff', password='staff123', is_staff=True
        )
        self.pro_refresh = RefreshToken.for_user(self.pro_user)

        self.simple_movie = Movie.objects.create(
            movie_name='Media Simple', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Media Pro', year=2024,
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=2',
            movie_image='pro.jpg', status_movie='pro'
        )
        self.simple_language = MovieLanguage.objects.create(
            movie=self.simple_movie, language='ru',
            video='movie_videos/simple.mp4'
        )
        self.pro_language = MovieLanguage.objects.create(
            movie=self.pro_movie, language='ru',
            video='movie_videos/pro.mp4'
        )
        self.simple_moment = Moments.objects.create(
            movie=self.simple_movie, movie_moment='movie_moment/simple.jpg'
        )
        self.pro_moment = Moments.objects.create(
            movie=self.pro_movie, movie_moment='movie_moment/pro.jpg'
        )

        self._write('movie_videos/simple.mp4', b'simple-video')
        self._write('movie_videos/pro.mp4', b'pro-video')
        self._write('movie_moment/simple.jpg', b'simple-moment')
        self._write('movie_moment/pro.jpg', b'pro-moment')
        self._write('movie_image/public.jpg', b'public-image')
        self._write('movie_videos/orphan.mp4', b'orphan')

    def _write(self, relative_path, content):
        full_path = os.path.join(self.media_root, relative_path)
        os.makedirs(os.path.dirname(full_path), exist_ok=True)
        with open(full_path, 'wb') as file_handle:
            file_handle.write(content)

    def test_public_and_simple_media_are_open(self):
        response = self.client.get('/media/movie_videos/simple.mp4')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(response.streaming_content), b'simple-video')  # type: ignore[attr-defined]

        response = self.client.get('/media/movie_image/public.jpg')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(response.streaming_content), b'public-image')  # type: ignore[attr-defined]

    def test_pro_media_forbidden_without_token(self):
        response = self.client.get('/media/movie_videos/pro.mp4')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

        self.client.force_login(self.simple_user)
        response = self.client.get('/media/movie_videos/pro.mp4')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_pro_video_signed_url_from_api(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/movie_language/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = next(
            item for item in response.data['results']
            if item['id'] == self.pro_language.id
        )
        parts = urlsplit(item['video'])
        self.assertTrue(parts.query)
        media = self.client.get(f'{parts.path}?{parts.query}')
        self.assertEqual(media.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(media.streaming_content), b'pro-video')  # type: ignore[attr-defined]

    def test_pro_moment_signed_url_from_api(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/moment/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        item = next(
            item for item in response.data['results']
            if item['id'] == self.pro_moment.id
        )
        parts = urlsplit(item['movie_moment'])
        self.assertTrue(parts.query)
        media = self.client.get(f'{parts.path}?{parts.query}')
        self.assertEqual(media.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(media.streaming_content), b'pro-moment')  # type: ignore[attr-defined]

    def test_staff_session_can_access_pro_media(self):
        self.client.force_login(self.staff_user)
        response = self.client.get('/media/movie_videos/pro.mp4')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_tampered_token_is_forbidden(self):
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get('/en/movie_language/')
        item = next(
            item for item in response.data['results']
            if item['id'] == self.pro_language.id
        )
        parts = urlsplit(item['video'])
        response = self.client.get(f'{parts.path}?token=bad')
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_unknown_file_in_protected_dir_is_404(self):
        response = self.client.get('/media/movie_videos/orphan.mp4')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_path_traversal_is_rejected(self):
        response = self.client.get('/media/%2e%2e/manage.py')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_directory_path_is_404(self):
        response = self.client.get('/media/movie_image')
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_x_accel_redirect_header(self):
        self.client.force_login(self.staff_user)
        with self.settings(USE_X_ACCEL_REDIRECT=True):
            response = self.client.get('/media/movie_videos/pro.mp4')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(
            response['X-Accel-Redirect'],
            '/__protected_media__/movie_videos/pro.mp4'
        )


# ==================== P2-12: ЛОКАЛИЗАЦИЯ И ИНТЕГРАЦИЯ ====================

@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class LocalizationAPITest(APITestCase):
    """P2-12: маршруты /ru/ и /ky/ отдают переводы контента."""

    def setUp(self):
        self.country = Country.objects.create(
            country_name='USA', country_name_ru='США', country_name_ky='АКШ',
        )
        self.genre = Genre.objects.create(
            genre_name='Drama', genre_name_ru='Драма', genre_name_ky='Драма',
        )
        self.director = Director.objects.create(
            director_name='Nolan', director_name_ru='Нолан', director_name_ky='Нолан',
            director_bio='Bio', director_bio_ru='Био', director_bio_ky='Био',
            director_birth_date=date(1970, 7, 30),
        )
        self.actor = Actor.objects.create(
            actor_name='DiCaprio', actor_name_ru='ДиКаприо', actor_name_ky='ДиКаприо',
            actor_bio='Bio', actor_bio_ru='Био', actor_bio_ky='Био',
            actor_birth_date=date(1974, 11, 11),
        )
        self.movie = Movie.objects.create(
            movie_name='English title',
            movie_name_ru='Русское название',
            movie_name_ky='Кыргызча аталышы',
            descriptions='English description',
            descriptions_ru='Русское описание',
            descriptions_ky='Кыргызча сүрөттөмө',
            year=2024, movie_time=120, status_movie='simple',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='localization.jpg',
        )
        self.movie.country.add(self.country)
        self.movie.genre.add(self.genre)
        self.movie.director.add(self.director)
        self.movie.actor.add(self.actor)

    def _movie_list_item(self, language):
        response = self.client.get(f'/{language}/movie/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response['Content-Language'], language)
        return response, next(
            item for item in response.data['results']
            if item['id'] == self.movie.id
        )

    def test_ru_list_and_detail_use_russian_translations(self):
        _, item = self._movie_list_item('ru')
        self.assertEqual(item['movie_name'], 'Русское название')
        self.assertEqual(item['country'][0]['country_name'], 'США')
        self.assertEqual(item['genre'][0]['genre_name'], 'Драма')

        detail = self.client.get(f'/ru/movie/{self.movie.id}/')
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail['Content-Language'], 'ru')
        self.assertEqual(detail.data['movie_name'], 'Русское название')
        self.assertEqual(detail.data['descriptions'], 'Русское описание')
        self.assertEqual(detail.data['director'][0]['director_name'], 'Нолан')
        self.assertEqual(detail.data['actor'][0]['actor_name'], 'ДиКаприо')

    def test_ky_list_and_detail_use_kyrgyz_translations(self):
        _, item = self._movie_list_item('ky')
        self.assertEqual(item['movie_name'], 'Кыргызча аталышы')
        self.assertEqual(item['country'][0]['country_name'], 'АКШ')

        detail = self.client.get(f'/ky/movie/{self.movie.id}/')
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail['Content-Language'], 'ky')
        self.assertEqual(detail.data['movie_name'], 'Кыргызча аталышы')
        self.assertEqual(detail.data['descriptions'], 'Кыргызча сүрөттөмө')

    def test_en_keeps_default_translations(self):
        _, item = self._movie_list_item('en')
        self.assertEqual(item['movie_name'], 'English title')
        detail = self.client.get(f'/en/movie/{self.movie.id}/')
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data['descriptions'], 'English description')


@skipUnless(
    connection.vendor == 'postgresql',
    'Требуется PostgreSQL (запуск с POSTGRES_DB=...)',
)
class PostgreSQLIntegrationTest(TestCase):
    """P2-12: ограничения и уникальность реально проверяются PostgreSQL."""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='pguser', email='pg@test.com', password='pgpass123'
        )
        self.other = Profile.objects.create_user(
            username='pgother', email='other@test.com', password='pgpass123'
        )
        self.movie = Movie.objects.create(
            movie_name='PostgreSQL Movie', year=2024,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='pg.jpg',
        )

    def test_database_backend_is_postgresql(self):
        self.assertEqual(connection.vendor, 'postgresql')
        self.assertIn('postgresql', connection.settings_dict['ENGINE'])

    def test_case_insensitive_email_uniqueness(self):
        with self.assertRaises(IntegrityError), transaction.atomic():
            Profile.objects.create_user(
                username='pgduplicate', email='PG@TEST.COM', password='pgpass123'
            )

        first_empty = Profile.objects.create_user(
            username='pgempty1', email='', password='pgpass123'
        )
        second_empty = Profile.objects.create_user(
            username='pgempty2', email='', password='pgpass123'
        )
        self.assertNotEqual(first_empty.pk, second_empty.pk)

    def test_rating_and_language_constraints(self):
        root = Rating.objects.create(
            user=self.user, movie=self.movie, stars=8, text='Корень'
        )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(
                user=self.other, movie=self.movie, stars=None, text='Без звёзд'
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(
                user=self.other, movie=self.movie, stars=0, text='Ноль'
            )
        with self.assertRaises(IntegrityError), transaction.atomic():
            Rating.objects.create(
                user=self.user, movie=self.movie, stars=7, text='Дубль'
            )
        reply = Rating.objects.create(
            user=self.user, movie=self.movie, parent=root, text='Ответ'
        )
        self.assertIsNotNone(reply.pk)

        MovieLanguage.objects.create(movie=self.movie, language='en')
        with self.assertRaises(IntegrityError), transaction.atomic():
            MovieLanguage.objects.create(movie=self.movie, language='en')


@skipUnless(
    connection.vendor == 'postgresql',
    'Реальная конкурентность проверяется на PostgreSQL (POSTGRES_DB=...)',
)
@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RealConcurrencyTest(TransactionTestCase):
    """P2-12: реальные параллельные запросы на PostgreSQL без mock'ов IntegrityError."""

    def setUp(self):
        cache.clear()
        self.user = Profile.objects.create_user(
            username='concurrent', email='threads@test.com', password='racepass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Concurrent Movie', year=2024,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='race.jpg',
        )
        refresh = RefreshToken.for_user(self.user)
        self.access = str(refresh.access_token)

    def _run_concurrent_posts(self, path, payloads, model, authenticated=True):
        barrier = threading.Barrier(len(payloads), timeout=10)
        original_save = model.save
        results = []
        errors = []

        def synchronized_save(instance, *args, **kwargs):
            barrier.wait()
            return original_save(instance, *args, **kwargs)

        def worker(payload):
            try:
                client = APIClient()
                if authenticated:
                    client.credentials(
                        HTTP_AUTHORIZATION=f'Bearer {self.access}'
                    )
                response = client.post(path, payload, format='json')
                results.append((response.status_code, response.data))
            except Exception as exc:
                errors.append(exc)
            finally:
                connections.close_all()

        with patch.object(model, 'save', synchronized_save):
            threads = [
                threading.Thread(target=worker, args=(payload,))
                for payload in payloads
            ]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join(timeout=30)

        self.assertFalse(
            any(thread.is_alive() for thread in threads),
            'Потоки не завершились за 30 секунд',
        )
        self.assertEqual(errors, [])
        self.assertEqual(len(results), len(payloads))
        return results

    def test_concurrent_root_rating_allows_only_one(self):
        payload = {'movie': self.movie.id, 'stars': 9, 'text': 'Гонка'}
        results = self._run_concurrent_posts(
            '/en/rating/', [payload, payload], Rating
        )
        self.assertEqual(sorted(code for code, _ in results), [201, 400])
        self.assertTrue(
            any('movie' in data for code, data in results if code == 400)
        )
        self.assertEqual(
            Rating.objects.filter(
                user=self.user, movie=self.movie, parent__isnull=True
            ).count(),
            1,
        )

    def test_concurrent_favorite_creation_is_idempotent(self):
        results = self._run_concurrent_posts(
            '/en/favorite/', [{}, {}], Favorite
        )
        self.assertEqual(sorted(code for code, _ in results), [200, 201])
        self.assertEqual(len({data['id'] for _, data in results}), 1)
        self.assertEqual(Favorite.objects.filter(user=self.user).count(), 1)

    def test_concurrent_registration_with_same_email_allows_one(self):
        payloads = [
            {
                'username': 'race_email_one',
                'email': 'Race@Example.com',
                'password': 'strongpass123',
            },
            {
                'username': 'race_email_two',
                'email': 'race@example.com',
                'password': 'strongpass123',
            },
        ]
        results = self._run_concurrent_posts(
            '/en/register/', payloads, Profile, authenticated=False
        )
        self.assertEqual(sorted(code for code, _ in results), [201, 400])
        self.assertEqual(
            Profile.objects.filter(email__iexact='race@example.com').count(),
            1,
        )


REDIS_CACHE_ENABLED = (
    django_settings.CACHES.get('default', {}).get('BACKEND')
    == 'django.core.cache.backends.redis.RedisCache'
)


@skipUnless(REDIS_CACHE_ENABLED, 'Требуется живой Redis (REDIS_URL=...)')
@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class LiveRedisTest(APITestCase):
    """P2-12: кэш и throttle реально работают через Redis."""

    def setUp(self):
        self.redis = redis.Redis.from_url(
            django_settings.REDIS_URL,
            socket_connect_timeout=3,
            socket_timeout=3,
        )
        self.addCleanup(self.redis.close)
        self.assertEqual(self.redis.ping(), True)
        self.user = Profile.objects.create_user(
            username='redisuser', email='redis@test.com', password='redispass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Redis Movie', year=2024,
            movie_time=100, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='redis.jpg',
        )
        refresh = RefreshToken.for_user(self.user)
        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {refresh.access_token}'
        )

    def test_cache_roundtrip_is_stored_in_redis(self):
        cache.set('p2-12-live-probe', 'ok', timeout=30)
        key = caches['default'].make_key('p2-12-live-probe')
        self.assertTrue(self.redis.exists(key))
        self.assertGreater(self.redis.ttl(key), 0)
        self.assertEqual(cache.get('p2-12-live-probe'), 'ok')
        cache.delete('p2-12-live-probe')

    def test_rating_throttle_counter_is_stored_in_redis(self):
        payload = {'movie': self.movie.id, 'stars': 8, 'text': 'Лимит'}
        with patch.object(
            WriteScopedRateThrottle, 'THROTTLE_RATES', {'rating': '1/min'}
        ):
            first = self.client.post('/en/rating/', payload)
            second = self.client.post('/en/rating/', payload)
        self.assertEqual(first.status_code, status.HTTP_201_CREATED)
        self.assertEqual(
            second.status_code, status.HTTP_429_TOO_MANY_REQUESTS
        )
        key = caches['default'].make_key(
            f'throttle_rating_{self.user.pk}'
        )
        self.assertTrue(self.redis.exists(key))
        self.assertGreater(self.redis.ttl(key), 0)
