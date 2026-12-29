from typing import TYPE_CHECKING

from django.contrib.auth.models import AbstractUser
from django.core.validators import FileExtensionValidator, MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Avg, Q
from django.db.models.functions import Lower
from django.utils import timezone
from phonenumber_field.modelfields import PhoneNumberField

from .validators import (
    ALLOWED_VIDEO_EXTENSIONS,
    validate_birth_date,
    validate_image_upload,
    validate_video_upload,
)

# Статусы пользователей и контента
STATUS_CHOICES = (
    ('pro', 'pro'),
    ('simple', 'simple')
)

LANGUAGE_CHOICES = (
    ('en', 'English'),
    ('ru', 'Russian'),
    ('ky', 'Kyrgyz'),
)


def calculate_age(birth_date, today=None):
    """Вычисляет полный возраст по дате рождения на today (по умолчанию сегодня)."""
    if birth_date is None:
        return None
    today = today or timezone.localdate()
    return today.year - birth_date.year - (
        (today.month, today.day) < (birth_date.month, birth_date.day)
    )


class Profile(AbstractUser):
    """Расширение стандартного пользователя: телефон, возраст, аватар, статус"""
    phone_number = PhoneNumberField(null=True, blank=True)
    age = models.PositiveSmallIntegerField(validators=[MinValueValidator(12), MaxValueValidator(75)],
                                           null=True, blank=True)
    avatar = models.ImageField(
        upload_to='user_avatar/', null=True, blank=True,
        validators=[validate_image_upload],
    )
    status = models.CharField(choices=STATUS_CHOICES, default='simple')

    class Meta:
        constraints = [
            models.UniqueConstraint(
                Lower('email'),
                condition=~Q(email=''),
                name='unique_profile_email_case_insensitive',
            ),
        ]

    def __str__(self):
        full_name = f'{self.first_name} {self.last_name}'.strip()
        return full_name or self.username


class Country(models.Model):
    """Страна-продюсер фильма"""
    if TYPE_CHECKING:
        objects: models.Manager['Country']

    country_name = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.country_name


class Director(models.Model):
    """Режиссёр фильма"""
    if TYPE_CHECKING:
        objects: models.Manager['Director']

    director_name = models.CharField(max_length=64)
    director_bio = models.TextField()
    director_birth_date = models.DateField(validators=[validate_birth_date])
    director_image = models.ImageField(
        upload_to='director_image/', null=True, blank=True,
        validators=[validate_image_upload],
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.director_name

    @property
    def director_age(self):
        return calculate_age(self.director_birth_date)


class Actor(models.Model):
    """Актёр фильма"""
    if TYPE_CHECKING:
        objects: models.Manager['Actor']

    actor_name = models.CharField(max_length=64)
    actor_bio = models.TextField()
    actor_birth_date = models.DateField(validators=[validate_birth_date])
    actor_image = models.ImageField(
        upload_to='actor_image/', null=True, blank=True,
        validators=[validate_image_upload],
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.actor_name

    @property
    def actor_age(self):
        return calculate_age(self.actor_birth_date)


class Genre(models.Model):
    """Жанр фильма"""
    if TYPE_CHECKING:
        objects: models.Manager['Genre']

    genre_name = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.genre_name


class Movie(models.Model):
    """Фильм: название, год, страна, режиссёр, актёры, жанр, видео, рейтинг"""
    if TYPE_CHECKING:
        objects: models.Manager['Movie']

    movie_name = models.CharField(max_length=64)
    year = models.PositiveSmallIntegerField()
    country = models.ManyToManyField(Country, related_name='countries')
    director = models.ManyToManyField(Director)
    actor = models.ManyToManyField(Actor)
    genre = models.ManyToManyField(Genre)
    TYPES_CHOICES = (
        ('144p', '144p'),
        ('270p', '270p'),
        ('360p', '360p'),
        ('480p', '480p'),
        ('720p', '720p'),
        ('1080p', '1080p'),
    )
    types = models.CharField(choices=TYPES_CHOICES, default='360p')
    movie_time = models.PositiveSmallIntegerField()  # длительность в минутах
    descriptions = models.TextField()
    movie_trailer = models.URLField()
    movie_image = models.ImageField(
        upload_to='movie_image/', validators=[validate_image_upload],
    )
    status_movie = models.CharField(choices=STATUS_CHOICES, default='simple')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.movie_name

    def get_avg_rating(self):
        """Средний рейтинг фильма (учитываются только корневые оценки)"""
        if hasattr(self, 'annotated_avg_rating'):
            avg = self.annotated_avg_rating
            return round(avg, 2) if avg is not None else 0
        result = self.ratings.filter(parent__isnull=True).aggregate(avg=Avg('stars'))
        return round(result['avg'], 2) if result['avg'] is not None else 0

    def get_count_people(self):
        """Количество оценок (без учёта ответов/комментариев)"""
        if hasattr(self, 'annotated_count_people'):
            return self.annotated_count_people
        return self.ratings.filter(parent__isnull=True).count()


class MovieLanguage(models.Model):
    """Язык и видеофайл фильма"""
    language = models.CharField(max_length=32, choices=LANGUAGE_CHOICES)
    video = models.FileField(
        upload_to='movie_videos/', null=True, blank=True,
        validators=[
            FileExtensionValidator(
                allowed_extensions=ALLOWED_VIDEO_EXTENSIONS,
                message='Недопустимый формат видео. Разрешены MP4, WebM и MOV.',
            ),
            validate_video_upload,
        ],
    )
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='languages')

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['movie', 'language'],
                name='unique_movie_language',
            ),
        ]

    def __str__(self):
        return f'{self.get_language_display()} - {self.movie.movie_name}'


class Moments(models.Model):
    """Кадры/скриншоты из фильма"""
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='moments')
    movie_moment = models.ImageField(
        upload_to='movie_moment/',
        validators=[validate_image_upload],
    )

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.movie.movie_name}'


MAX_RATING_DEPTH = 3


class Rating(models.Model):
    """Отзыв и оценка фильма пользователем. Поддержка вложенных комментариев через parent"""
    user = models.ForeignKey(Profile, on_delete=models.CASCADE)
    parent = models.ForeignKey(
        'self', on_delete=models.CASCADE, null=True, blank=True,
        related_name='replies',
    )
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='ratings')
    stars = models.PositiveSmallIntegerField(
        choices=[(i, str(i)) for i in range(1, 11)],
        null=True, blank=True,
    )
    text = models.TextField(blank=True)
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'movie'],
                condition=Q(parent__isnull=True),
                name='unique_root_rating_per_user_movie',
            ),
            models.CheckConstraint(
                condition=Q(stars__isnull=True) | Q(stars__gte=1, stars__lte=10),
                name='rating_stars_range',
            ),
            models.CheckConstraint(
                condition=Q(parent__isnull=False) | Q(stars__isnull=False),
                name='rating_root_requires_stars',
            ),
        ]

    def get_ancestors(self):
        """Родительские оценки от parent до корня. None — если в цепочке цикл."""
        ancestors = []
        seen = {self.pk} if self.pk is not None else set()
        current = self.parent
        while current is not None:
            if current.pk in seen:
                return None
            seen.add(current.pk)
            ancestors.append(current)
            current = current.parent
        return ancestors

    def get_depth(self):
        """Глубина вложенности: 0 — корневая оценка, 1 — ответ и т.д."""
        ancestors = self.get_ancestors()
        if ancestors is None:
            return None
        return len(ancestors)

    def __str__(self):
        return f'{self.user} - {self.movie.movie_name}'


class Favorite(models.Model):
    """Избранное пользователя (список)"""
    user = models.OneToOneField(Profile, on_delete=models.CASCADE)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return str(self.user)


class FavoriteMovie(models.Model):
    """Фильм в избранном"""
    favorite = models.ForeignKey(Favorite, on_delete=models.CASCADE)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['favorite', 'movie'],
                name='unique_favorite_movie',
            ),
        ]

    def __str__(self):
        return f'{self.favorite} - {self.movie.movie_name}'


class History(models.Model):
    """История просмотров фильма (много записей на пользователя)"""
    user = models.ForeignKey(Profile, on_delete=models.CASCADE, related_name='history')
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE)
    viewed_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        indexes = [
            models.Index(
                fields=['user', 'viewed_at'],
                name='history_user_viewed_idx',
            ),
        ]

    def __str__(self):
        return f'{self.user} - {self.movie.movie_name}'