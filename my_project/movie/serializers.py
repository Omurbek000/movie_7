from rest_framework import serializers
from drf_spectacular.utils import extend_schema_field
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from .models import (Profile, Country, Director, Actor, Genre, Movie,
                     MovieLanguage, Moments, Rating, Favorite, FavoriteMovie, History)
from .media_views import protected_media_url
from .permissions import has_pro_access


# ==================== АУТЕНТИФИКАЦИЯ ====================

class UserSerializer(serializers.ModelSerializer):
    """Сериализатор регистрации пользователя. Возвращает JWT-токены после создания"""
    class Meta:
        model = Profile
        fields = ['id', 'username', 'email', 'password', 'first_name', 'last_name',
                  'age', 'phone_number', 'status']
        extra_kwargs = {
            'password': {'write_only': True},
            'status': {'read_only': True},
        }

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        user = Profile.objects.create_user(**validated_data)
        return user

    def to_representation(self, instance):
        refresh = RefreshToken.for_user(instance)
        return {
            'user': {
                'id': instance.id,
                'username': instance.username,
                'email': instance.email,
                'first_name': instance.first_name,
                'last_name': instance.last_name,
            },
            'access': str(refresh.access_token),
            'refresh': str(refresh)
        }


class LoginSerializer(serializers.Serializer):
    """Сериализатор входа: проверяет username/password, возвращает JWT"""
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        username = data.get('username')
        password = data.get('password')
        user = Profile.objects.filter(username=username).first()
        user = authenticate(username=user.username, password=password) if user else None
        if not user:
            raise serializers.ValidationError("Неверные учетные данные")
        return {'user': user}

    def to_representation(self, instance):
        user = instance['user']
        refresh = RefreshToken.for_user(user)
        return {
            'user': {
                'id': user.id,
                'username': user.username,
                'email': user.email,
                'first_name': user.first_name,
                'last_name': user.last_name,
                'status': user.status,
            },
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        }


class LogoutSerializer(serializers.Serializer):
    """Сериализатор выхода: блокирует refresh-токен"""
    refresh = serializers.CharField(required=True)

    def validate(self, data):
        try:
            token = RefreshToken(data['refresh'])
            return data
        except TokenError:
            raise serializers.ValidationError({'detail': 'Недействительный токен.'})

    def save(self):
        token = RefreshToken(self.validated_data['refresh'])
        token.blacklist()


# ==================== ПРОФИЛЬ ====================

class ProfileSerializer(serializers.ModelSerializer):
    """Полный профиль пользователя (CRUD). status меняет только админ."""
    class Meta:
        model = Profile
        fields = ['id', 'username', 'email', 'first_name', 'last_name',
                  'phone_number', 'age', 'avatar', 'status', 'data_registered']
        read_only_fields = ['id', 'data_registered', 'status']


class ProfileSimpleSerializer(serializers.ModelSerializer):
    """Краткая информация о пользователе (для вложений в Rating)"""
    class Meta:
        model = Profile
        fields = ['id', 'first_name', 'last_name']


# ==================== СПРАВОЧНИКИ ====================

class CountrySerializer(serializers.ModelSerializer):
    """Страна (без вложенных фильмов)"""
    class Meta:
        model = Country
        fields = ['id', 'country_name']


class DirectorSerializer(serializers.ModelSerializer):
    """Режиссёр"""
    class Meta:
        model = Director
        fields = ['id', 'director_name', 'director_bio', 'director_age', 'director_image']


class ActorSerializer(serializers.ModelSerializer):
    """Актёр"""
    class Meta:
        model = Actor
        fields = ['id', 'actor_name', 'actor_bio', 'actor_age', 'actor_image']


class GenreSerializer(serializers.ModelSerializer):
    """Жанр"""
    class Meta:
        model = Genre
        fields = ['id', 'genre_name']


# ==================== РЕЙТИНГ (до фильмов, т.к. MovieDetailSerializer ссылается) ====================

class RatingSerializer(serializers.ModelSerializer):
    """Отзыв/оценка фильма с вложенными комментариями"""
    user = ProfileSimpleSerializer(read_only=True)
    created_date = serializers.DateTimeField(format='%d-%m-%Y %H:%M', read_only=True)

    class Meta:
        model = Rating
        fields = ['id', 'user', 'parent', 'movie', 'text', 'stars', 'created_date']
        read_only_fields = ['id', 'user', 'created_date']

    def validate_stars(self, value):
        if value < 1 or value > 10:
            raise serializers.ValidationError("Оценка должна быть от 1 до 10")
        return value

    def validate(self, attrs):
        request = self.context.get('request')
        if request is None or not request.user.is_authenticated:
            return attrs

        movie = attrs.get('movie', getattr(self.instance, 'movie', None))
        parent = attrs.get('parent', getattr(self.instance, 'parent', None))

        protected_movie = movie or (parent.movie if parent is not None else None)
        if (protected_movie is not None
                and protected_movie.status_movie == 'pro'
                and not has_pro_access(request.user)):
            raise serializers.ValidationError(
                {'movie': 'Фильм доступен только Pro-пользователям.'}
            )

        if parent is not None:
            if movie is not None and parent.movie_id != movie.id:
                raise serializers.ValidationError(
                    {'parent': 'Комментарий относится к другому фильму.'}
                )
            return attrs

        # Одна корневая оценка на пользователя и фильм.
        duplicates = Rating.objects.filter(
            user=request.user, movie=movie, parent__isnull=True
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                {'movie': 'Вы уже оценили этот фильм.'}
            )
        return attrs


# ==================== ФИЛЬМЫ ====================

class MovieLanguageSerializer(serializers.ModelSerializer):
    """Язык и видеофайл фильма. Для Pro-фильма возвращается signed URL."""
    class Meta:
        model = MovieLanguage
        fields = ['id', 'movie', 'language', 'video']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.video and instance.movie.status_movie == 'pro':
            data['video'] = protected_media_url(
                instance.video.name, self.context.get('request')
            )
        return data


class MomentsSerializer(serializers.ModelSerializer):
    """Кадр/скриншот из фильма. Для Pro-фильма возвращается signed URL."""
    class Meta:
        model = Moments
        fields = ['id', 'movie', 'movie_moment']

    def to_representation(self, instance):
        data = super().to_representation(instance)
        if instance.movie_moment and instance.movie.status_movie == 'pro':
            data['movie_moment'] = protected_media_url(
                instance.movie_moment.name, self.context.get('request')
            )
        return data


class MovieListSerializer(serializers.ModelSerializer):
    """Список фильмов (краткая карточка для ленты)"""
    year = serializers.DateField(format='%Y')
    country = CountrySerializer(many=True, read_only=True)
    genre = GenreSerializer(many=True, read_only=True)

    class Meta:
        model = Movie
        fields = ['id', 'movie_image', 'movie_name', 'year', 'country', 'genre', 'status_movie']


class MovieDetailSerializer(serializers.ModelSerializer):
    """Детальная информация о фильме со всеми связями"""
    year = serializers.DateField(format='%d-%m-%Y')
    country = CountrySerializer(many=True, read_only=True)
    genre = GenreSerializer(many=True, read_only=True)
    director = DirectorSerializer(many=True, read_only=True)
    actor = ActorSerializer(many=True, read_only=True)
    languages = MovieLanguageSerializer(many=True, read_only=True)
    moments = MomentsSerializer(many=True, read_only=True)
    ratings = RatingSerializer(many=True, read_only=True)
    avg_rating = serializers.SerializerMethodField()
    count_people = serializers.SerializerMethodField()

    class Meta:
        model = Movie
        fields = ['id', 'movie_image', 'movie_name', 'year', 'country', 'director', 'genre',
                  'types', 'movie_trailer', 'movie_time', 'actor', 'descriptions', 'status_movie',
                  'languages', 'moments', 'ratings', 'avg_rating', 'count_people']

    def get_avg_rating(self, obj) -> float:
        return obj.get_avg_rating()

    def get_count_people(self, obj) -> int:
        return obj.get_count_people()


# ==================== СТРАНА (с фильмами) ====================

class CountryDetailSerializer(serializers.ModelSerializer):
    """Страна с вложенными фильмами (Pro-фильмы скрыты от Simple и анонимов)"""
    countries = serializers.SerializerMethodField()

    class Meta:
        model = Country
        fields = ['id', 'country_name', 'countries']

    @extend_schema_field(MovieListSerializer(many=True))
    def get_countries(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        movies = list(obj.countries.all())
        if not has_pro_access(user):
            movies = [movie for movie in movies if movie.status_movie == 'simple']
        return MovieListSerializer(movies, many=True, context=self.context).data


# ==================== ИЗБРАННОЕ ====================

class FavoriteSerializer(serializers.ModelSerializer):
    """Списки избранного пользователя. user всегда присваивается текущему пользователю."""
    class Meta:
        model = Favorite
        fields = ['id', 'user']
        read_only_fields = ['id', 'user']


class FavoriteMovieSerializer(serializers.ModelSerializer):
    """Фильм в избранном. favorite всегда присваивается текущему пользователю на бэкенде."""
    class Meta:
        model = FavoriteMovie
        fields = ['id', 'favorite', 'movie']
        read_only_fields = ['id', 'favorite']

    def validate(self, attrs):
        request = self.context.get('request')
        movie = attrs.get('movie', getattr(self.instance, 'movie', None))
        if request is None or not request.user.is_authenticated or movie is None:
            return attrs

        if movie.status_movie == 'pro' and not has_pro_access(request.user):
            raise serializers.ValidationError(
                {'movie': 'Фильм доступен только Pro-пользователям.'}
            )

        duplicates = FavoriteMovie.objects.filter(
            favorite__user=request.user, movie=movie
        )
        if self.instance is not None:
            duplicates = duplicates.exclude(pk=self.instance.pk)
        if duplicates.exists():
            raise serializers.ValidationError(
                {'movie': 'Этот фильм уже в избранном.'}
            )
        return attrs


# ==================== ИСТОРИЯ ====================

class HistorySerializer(serializers.ModelSerializer):
    """История просмотров. При чтении — вложенный фильм, при записи — id фильма.
    Pro-фильм недоступен Simple-пользователю ни на чтение, ни на запись."""
    movie_detail = serializers.SerializerMethodField()

    class Meta:
        model = History
        fields = ['id', 'user', 'movie', 'movie_detail', 'viewed_at']
        read_only_fields = ['id', 'user', 'viewed_at']

    def validate(self, attrs):
        request = self.context.get('request')
        if request is None or not request.user.is_authenticated:
            return attrs
        movie = attrs.get('movie', getattr(self.instance, 'movie', None))
        if (movie is not None
                and movie.status_movie == 'pro'
                and not has_pro_access(request.user)):
            raise serializers.ValidationError(
                {'movie': 'Фильм доступен только Pro-пользователям.'}
            )
        return attrs

    @extend_schema_field(MovieListSerializer(allow_null=True))
    def get_movie_detail(self, obj):
        request = self.context.get('request')
        user = getattr(request, 'user', None)
        if obj.movie.status_movie == 'pro' and not has_pro_access(user):
            return None
        return MovieListSerializer(obj.movie, context=self.context).data
