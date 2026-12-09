from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Avg, Q
from phonenumber_field.modelfields import PhoneNumberField
from django.core.validators import MinValueValidator, MaxValueValidator

# Статусы пользователей и контента
STATUS_CHOICES = (
    ('pro', 'pro'),
    ('simple', 'simple')
)


class Profile(AbstractUser):
    """Расширение стандартного пользователя: телефон, возраст, аватар, статус"""
    phone_number = PhoneNumberField(null=True, blank=True)
    age = models.PositiveSmallIntegerField(validators=[MinValueValidator(12), MaxValueValidator(75)],
                                           null=True, blank=True)
    avatar = models.ImageField(upload_to='user_avatar/', null=True, blank=True)
    status = models.CharField(choices=STATUS_CHOICES, default='simple')
    data_registered = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        full_name = f'{self.first_name} {self.last_name}'.strip()
        return full_name or self.username


class Country(models.Model):
    """Страна-продюсер фильма"""
    country_name = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.country_name


class Director(models.Model):
    """Режиссёр фильма"""
    director_name = models.CharField(max_length=64)
    director_bio = models.TextField()
    director_age = models.PositiveSmallIntegerField(validators=[MinValueValidator(16), MaxValueValidator(95)])
    director_image = models.ImageField(upload_to='director_image/', null=True, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.director_name


class Actor(models.Model):
    """Актёр фильма"""
    actor_name = models.CharField(max_length=64)
    actor_bio = models.TextField()
    actor_age = models.PositiveSmallIntegerField(validators=[MinValueValidator(0), MaxValueValidator(100)])
    actor_image = models.ImageField(upload_to='actor_image/', null=True, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.actor_name


class Genre(models.Model):
    """Жанр фильма"""
    genre_name = models.CharField(max_length=64, unique=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.genre_name


class Movie(models.Model):
    """Фильм: название, год, страна, режиссёр, актёры, жанр, видео, рейтинг"""
    movie_name = models.CharField(max_length=64)
    year = models.DateField()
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
    movie_image = models.ImageField(upload_to='movie_image/')
    status_movie = models.CharField(choices=STATUS_CHOICES, default='simple')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return self.movie_name

    def get_avg_rating(self):
        """Средний рейтинг фильма (учитываются только корневые оценки)"""
        result = self.ratings.filter(parent__isnull=True).aggregate(avg=Avg('stars'))
        return round(result['avg'], 2) if result['avg'] is not None else 0

    def get_count_people(self):
        """Количество оценок (без учёта ответов/комментариев)"""
        return self.ratings.filter(parent__isnull=True).count()


class MovieLanguage(models.Model):
    """Язык и видеофайл фильма"""
    language = models.CharField(max_length=32)
    video = models.FileField(upload_to='movie_videos/', null=True, blank=True)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='languages')

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.language} - {self.movie.movie_name}'


class Moments(models.Model):
    """Кадры/скриншоты из фильма"""
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='moments')
    movie_moment = models.ImageField(upload_to='movie_moment/', null=True, blank=True)

    class Meta:
        ordering = ['id']

    def __str__(self):
        return f'{self.movie.movie_name}'


class Rating(models.Model):
    """Отзыв и оценка фильма пользователем. Поддержка вложенных комментариев через parent"""
    user = models.ForeignKey(Profile, on_delete=models.CASCADE)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True)
    movie = models.ForeignKey(Movie, on_delete=models.CASCADE, related_name='ratings')
    stars = models.PositiveSmallIntegerField(choices=[(i, str(i)) for i in range(1, 11)])
    text = models.TextField()
    created_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['id']
        constraints = [
            models.UniqueConstraint(
                fields=['user', 'movie'],
                condition=Q(parent__isnull=True),
                name='unique_root_rating_per_user_movie',
            ),
        ]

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

    def __str__(self):
        return f'{self.user} - {self.movie.movie_name}'