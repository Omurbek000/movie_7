import os
import shutil
import tempfile
from urllib.parse import urlsplit

from django.test import TestCase, override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken
from datetime import date

from .models import (Profile, Country, Director, Actor, Genre, Movie,
                     MovieLanguage, Moments, Rating, Favorite, FavoriteMovie, History)

Profile = get_user_model()

ROOT_URLCONF = 'movie.tests_i18n_urls'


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
            director_name='Таранов', director_bio='Био', director_age=45
        )
        self.actor = Actor.objects.create(
            actor_name='Сидоров', actor_bio='Био', actor_age=30
        )
        self.genre = Genre.objects.create(genre_name='Комедия')
        self.movie = Movie.objects.create(
            movie_name='Тест Фильм', year=date(2024, 1, 1),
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
            language='Русский', movie=self.movie
        )
        self.assertIn('Русский', str(lang))
        self.assertIn('Тест Фильм', str(lang))

    def test_moments_str(self):
        moment = Moments.objects.create(movie=self.movie)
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
            movie_name='Фильм', year=date(2024, 1, 1),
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
            director_name='Нолан', director_bio='Био', director_age=55
        )
        self.actor = Actor.objects.create(
            actor_name='ДиКаприо', actor_bio='Био', actor_age=50
        )
        self.movie = Movie.objects.create(
            movie_name='Интерстеллар', year=date(2014, 11, 7),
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
            movie_name='Французский фильм', year=date(2020, 1, 1),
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


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RatingAPITest(APITestCase):
    """Тесты API рейтингов"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='rater', password='ratepass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Фильм для рейтинга', year=date(2023, 1, 1),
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
            movie_name='Другой фильм', year=date(2022, 1, 1),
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


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class FavoriteAPITest(APITestCase):
    """Тесты API избранного"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='favuser', password='favpass123'
        )
        self.movie = Movie.objects.create(
            movie_name='Любимый фильм', year=date(2022, 1, 1),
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
class HistoryAPITest(APITestCase):
    """Тесты API истории просмотров"""

    def setUp(self):
        self.user = Profile.objects.create_user(
            username='historyuser', password='history123'
        )
        self.movie = Movie.objects.create(
            movie_name='Просмотренный фильм', year=date(2021, 1, 1),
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
            movie_name='Второй фильм', year=date(2020, 1, 1),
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
            'director_age': 40
        })
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)

    def test_director_create_unauthenticated(self):
        response = self.client.post('/en/director/', {
            'director_name': 'Режиссёр',
            'director_bio': 'Био',
            'director_age': 40
        })
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_director_list(self):
        Director.objects.create(
            director_name='Тест', director_bio='Био', director_age=30
        )
        response = self.client.get('/en/director/')
        self.assertEqual(response.status_code, status.HTTP_200_OK)

    def test_actor_create_authenticated(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')
        response = self.client.post('/en/actor/', {
            'actor_name': 'Новый актёр',
            'actor_bio': 'Биография',
            'actor_age': 35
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
            'director_name': 'Чужой', 'director_bio': 'Био', 'director_age': 30
        })
        actor = self.client.post('/en/actor/', {
            'actor_name': 'Чужой', 'actor_bio': 'Био', 'actor_age': 30
        })
        genre = self.client.post('/en/genre/', {'genre_name': 'Чужой'})

        self.assertEqual(director.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(actor.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(genre.status_code, status.HTTP_403_FORBIDDEN)

    def test_staff_can_create_movie_language_and_moment(self):
        movie = Movie.objects.create(
            movie_name='Фильм', year=date(2024, 1, 1),
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m.jpg'
        )
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {self.refresh.access_token}')

        language = self.client.post('/en/movie_language/', {
            'movie': movie.id, 'language': 'ru'
        })
        moment = self.client.post('/en/moment/', {'movie': movie.id})

        self.assertEqual(language.status_code, status.HTTP_201_CREATED)
        self.assertEqual(moment.status_code, status.HTTP_201_CREATED)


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
            movie_name='Простой фильм', year=date(2024, 1, 1),
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Про фильм', year=date(2024, 1, 1),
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
            movie_name='Доступный фильм', year=date(2024, 1, 1),
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Закрытый фильм', year=date(2024, 1, 1),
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
        self.simple_moment = Moments.objects.create(movie=self.simple_movie)
        self.pro_moment = Moments.objects.create(movie=self.pro_movie)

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
        names = [movie['movie_name'] for movie in response.data['countries']]
        self.assertIn('Доступный фильм', names)
        self.assertNotIn('Закрытый фильм', names)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.simple_refresh.access_token}'
        )
        response = self.client.get(f'/en/country/{self.country.id}/')
        names = [movie['movie_name'] for movie in response.data['countries']]
        self.assertIn('Доступный фильм', names)
        self.assertNotIn('Закрытый фильм', names)

        self.client.credentials(
            HTTP_AUTHORIZATION=f'Bearer {self.pro_refresh.access_token}'
        )
        response = self.client.get(f'/en/country/{self.country.id}/')
        names = [movie['movie_name'] for movie in response.data['countries']]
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
        names = [movie['movie_name'] for movie in response.data['countries']]
        self.assertIn('Закрытый фильм', names)


@override_settings(ROOT_URLCONF=ROOT_URLCONF)
class RatingOwnershipTest(APITestCase):
    """Пользователь может менять/удалять только свои отзывы"""

    def setUp(self):
        self.user_a = Profile.objects.create_user(username='aa', password='aaa123')
        self.user_b = Profile.objects.create_user(username='bb', password='bbb123')
        self.movie = Movie.objects.create(
            movie_name='Фильм', year=date(2024, 1, 1),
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
            movie_name='Фильм', year=date(2024, 1, 1),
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
    """Фильтры по году работают по компоненту года"""

    def setUp(self):
        self.movie_2020 = Movie.objects.create(
            movie_name='Фильм 2020', year=date(2020, 5, 5),
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='m2020.jpg', status_movie='simple'
        )
        self.movie_2022 = Movie.objects.create(
            movie_name='Фильм 2022', year=date(2022, 1, 1),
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
            movie_name='Media Simple', year=date(2024, 1, 1),
            movie_time=90, descriptions='Описание',
            movie_trailer='https://youtube.com/watch?v=1',
            movie_image='simple.jpg', status_movie='simple'
        )
        self.pro_movie = Movie.objects.create(
            movie_name='Media Pro', year=date(2024, 1, 1),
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
        self.assertEqual(b''.join(response.streaming_content), b'simple-video')

        response = self.client.get('/media/movie_image/public.jpg')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(b''.join(response.streaming_content), b'public-image')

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
        self.assertEqual(b''.join(media.streaming_content), b'pro-video')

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
        self.assertEqual(b''.join(media.streaming_content), b'pro-moment')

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
