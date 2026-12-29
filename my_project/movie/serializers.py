from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils.http import urlsafe_base64_decode
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import (
    BlacklistedToken,
    OutstandingToken,
)
from rest_framework_simplejwt.tokens import RefreshToken

from .media_views import protected_media_url
from .models import (
    MAX_RATING_DEPTH,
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
    Profile,
    Rating,
)
from .paginations import MoviePagination
from .permissions import has_pro_access

# ==================== АУТЕНТИФИКАЦИЯ ====================

def validate_unique_email(email, instance=None):
    """Email необязателен, но если указан — должен быть уникальным без учёта регистра."""
    if not email:
        return email
    queryset = Profile.objects.filter(email__iexact=email)
    if instance is not None and instance.pk:
        queryset = queryset.exclude(pk=instance.pk)
    if queryset.exists():
        raise serializers.ValidationError('Пользователь с таким email уже существует.')
    return email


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

    def validate_email(self, value):
        return validate_unique_email(value)

    def validate_password(self, value):
        validate_password(value)
        return value

    def create(self, validated_data):
        try:
            with transaction.atomic():
                user = Profile.objects.create_user(**validated_data)
                return user
        except IntegrityError:
            raise serializers.ValidationError(
                'Не удалось создать пользователя: username или email уже занят.'
            ) from None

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
        except TokenError:
            raise serializers.ValidationError({'detail': 'Недействительный токен.'}) from None
        request = self.context.get('request')
        if (request is not None
                and str(token.get('user_id')) != str(request.user.id)):
            raise serializers.ValidationError(
                {'detail': 'Нельзя отозвать чужой токен.'}
            )
        return data

    def save(self, **kwargs):
        token = RefreshToken(self.validated_data['refresh'])
        token.blacklist()


class SocialTokenUserSerializer(serializers.ModelSerializer):
    """Пользователь в ответе обмена OAuth-сессии на JWT"""
    class Meta:
        model = Profile
        fields = ['id', 'username', 'email', 'first_name', 'last_name', 'status']


class SocialTokenSerializer(serializers.Serializer):
    """Ответ обмена Django-сессии (после OAuth через allauth) на JWT"""
    user = SocialTokenUserSerializer(read_only=True)
    access = serializers.CharField(read_only=True)
    refresh = serializers.CharField(read_only=True)


def revoke_user_tokens(user):
    """Добавляет все активные refresh-токены пользователя в blacklist."""
    for token in OutstandingToken.objects.filter(user=user):
        BlacklistedToken.objects.get_or_create(token=token)


class PasswordChangeSerializer(serializers.Serializer):
    """Смена пароля авторизованным пользователем"""
    old_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_old_password(self, value):
        if not self.context['request'].user.check_password(value):
            raise serializers.ValidationError('Неверный текущий пароль.')
        return value

    def validate(self, attrs):
        user = self.context['request'].user
        if attrs['old_password'] == attrs['new_password']:
            raise serializers.ValidationError(
                {'new_password': 'Новый пароль должен отличаться от старого.'}
            )
        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {'new_password': list(exc.messages)}
            ) from None
        return attrs

    def save(self, **kwargs):
        user = self.context['request'].user
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        revoke_user_tokens(user)
        return user


class PasswordResetRequestSerializer(serializers.Serializer):
    """Запрос сброса пароля по email"""
    email = serializers.EmailField()


class PasswordResetConfirmSerializer(serializers.Serializer):
    """Установка нового пароля по uid + token из письма"""
    uid = serializers.CharField()
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        try:
            user_id = urlsafe_base64_decode(attrs['uid']).decode()
        except (TypeError, ValueError, OverflowError):
            user_id = None

        user = None
        if user_id and user_id.isdigit():
            user = Profile.objects.filter(
                pk=int(user_id), is_active=True
            ).first()
        if user is None or not default_token_generator.check_token(user, attrs['token']):
            raise serializers.ValidationError(
                {'token': 'Недействительный или просроченный токен.'}
            )

        try:
            validate_password(attrs['new_password'], user=user)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                {'new_password': list(exc.messages)}
            ) from None
        attrs['user'] = user
        return attrs

    def save(self, **kwargs):
        user = self.validated_data['user']
        user.set_password(self.validated_data['new_password'])
        user.save(update_fields=['password'])
        revoke_user_tokens(user)
        return user


# ==================== ПРОФИЛЬ ====================

class ProfileSerializer(serializers.ModelSerializer):
    """Полный профиль пользователя (CRUD). status меняет только админ."""
    class Meta:
        model = Profile
        fields = ['id', 'username', 'email', 'first_name', 'last_name',
                  'phone_number', 'age', 'avatar', 'status', 'date_joined']
        read_only_fields = ['id', 'date_joined', 'status']

    def validate_email(self, value):
        return validate_unique_email(value, self.instance)

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:
            if 'email' in validated_data:
                raise serializers.ValidationError(
                    {'email': 'Пользователь с таким email уже существует.'}
                ) from None
            raise serializers.ValidationError(
                {'username': 'Пользователь с таким username уже существует.'}
            ) from None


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
    """Режиссёр (возраст вычисляется из даты рождения)"""
    director_age = serializers.IntegerField(read_only=True)

    class Meta:
        model = Director
        fields = [
            'id', 'director_name', 'director_bio', 'director_birth_date',
            'director_age', 'director_image',
        ]


class ActorSerializer(serializers.ModelSerializer):
    """Актёр (возраст вычисляется из даты рождения)"""
    actor_age = serializers.IntegerField(read_only=True)

    class Meta:
        model = Actor
        fields = [
            'id', 'actor_name', 'actor_bio', 'actor_birth_date',
            'actor_age', 'actor_image',
        ]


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
        if value is not None and (value < 1 or value > 10):
            raise serializers.ValidationError("Оценка должна быть от 1 до 10")
        return value

    def validate(self, attrs):
        parent = attrs.get('parent', getattr(self.instance, 'parent', None))
        stars = attrs.get('stars', getattr(self.instance, 'stars', None))
        text = attrs.get('text', getattr(self.instance, 'text', ''))
        if parent is None and stars is None:
            raise serializers.ValidationError(
                {'stars': 'Для оценки нужно указать звёзды от 1 до 10.'}
            )
        if parent is not None and not (text or '').strip():
            raise serializers.ValidationError(
                {'text': 'Для ответа нужно заполнить текст.'}
            )

        request = self.context.get('request')
        if request is None or not request.user.is_authenticated:
            return attrs

        movie = attrs.get('movie', getattr(self.instance, 'movie', None))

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
            if self.instance is not None and parent.pk == self.instance.pk:
                raise serializers.ValidationError(
                    {'parent': 'Комментарий не может быть ответом на самого себя.'}
                )
            ancestors = parent.get_ancestors()
            if ancestors is None or (
                self.instance is not None
                and any(a.pk == self.instance.pk for a in ancestors)
            ):
                raise serializers.ValidationError(
                    {'parent': 'Нельзя ответить на собственный комментарий.'}
                )
            parent_changed = (
                self.instance is None or self.instance.parent_id != parent.pk
            )
            if parent_changed and len(ancestors) + 1 > MAX_RATING_DEPTH:
                raise serializers.ValidationError(
                    {'parent': f'Максимальная глубина вложенности — {MAX_RATING_DEPTH}.'}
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

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'movie': 'Вы уже оценили этот фильм.'}
            ) from None

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'movie': 'Вы уже оценили этот фильм.'}
            ) from None


class PaginatedRatingSerializer(serializers.Serializer):
    """Пагинированный список отзывов (вложен в детали фильма)"""
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = RatingSerializer(many=True)


# ==================== ФИЛЬМЫ ====================

class MovieLanguageSerializer(serializers.ModelSerializer):
    """Язык и видеофайл фильма. Для Pro-фильма возвращается signed URL."""
    class Meta:
        model = MovieLanguage
        fields = ['id', 'movie', 'language', 'video']
        validators: list[object] = []

    def validate(self, attrs):
        movie = attrs.get('movie', getattr(self.instance, 'movie', None))
        language = attrs.get('language', getattr(self.instance, 'language', None))
        if movie is not None and language is not None:
            duplicates = MovieLanguage.objects.filter(
                movie=movie, language=language
            )
            if self.instance is not None:
                duplicates = duplicates.exclude(pk=self.instance.pk)
            if duplicates.exists():
                raise serializers.ValidationError(
                    {'language': 'Для этого фильма этот язык уже указан.'}
                )
        return attrs

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'language': 'Для этого фильма этот язык уже указан.'}
            ) from None

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'language': 'Для этого фильма этот язык уже указан.'}
            ) from None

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
    country = CountrySerializer(many=True, read_only=True)
    genre = GenreSerializer(many=True, read_only=True)

    class Meta:
        model = Movie
        fields = ['id', 'movie_image', 'movie_name', 'year', 'country', 'genre', 'status_movie']


class PaginatedMovieListSerializer(serializers.Serializer):
    """Пагинированный список фильмов (вложен в детали страны)"""
    count = serializers.IntegerField()
    next = serializers.URLField(allow_null=True)
    previous = serializers.URLField(allow_null=True)
    results = MovieListSerializer(many=True)


class MovieDetailSerializer(serializers.ModelSerializer):
    """Детальная информация о фильме со всеми связями"""
    country = CountrySerializer(many=True, read_only=True)
    genre = GenreSerializer(many=True, read_only=True)
    director = DirectorSerializer(many=True, read_only=True)
    actor = ActorSerializer(many=True, read_only=True)
    languages = MovieLanguageSerializer(many=True, read_only=True)
    moments = MomentsSerializer(many=True, read_only=True)
    ratings = serializers.SerializerMethodField()
    avg_rating = serializers.SerializerMethodField()
    count_people = serializers.SerializerMethodField()

    class Meta:
        model = Movie
        fields = ['id', 'movie_image', 'movie_name', 'year', 'country', 'director', 'genre',
                  'types', 'movie_trailer', 'movie_time', 'actor', 'descriptions', 'status_movie',
                  'languages', 'moments', 'ratings', 'avg_rating', 'count_people']

    @extend_schema_field(PaginatedRatingSerializer)
    def get_ratings(self, obj):
        request = self.context['request']
        ratings = obj.ratings.select_related('user')
        paginator = MoviePagination()
        page: list[Rating] | None = paginator.paginate_queryset(
            ratings, request, view=self.context.get('view')
        )
        serializer = RatingSerializer(page, many=True, context=self.context)
        return paginator.get_paginated_response(serializer.data).data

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

    @extend_schema_field(PaginatedMovieListSerializer)
    def get_countries(self, obj):
        request = self.context['request']
        movies = obj.countries.all()
        if not has_pro_access(getattr(request, 'user', None)):
            movies = movies.filter(status_movie='simple')
        movies = movies.prefetch_related('country', 'genre')
        paginator = MoviePagination()
        page: list[Movie] | None = paginator.paginate_queryset(
            movies, request, view=self.context.get('view')
        )
        serializer = MovieListSerializer(page, many=True, context=self.context)
        return paginator.get_paginated_response(serializer.data).data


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

    def create(self, validated_data):
        try:
            with transaction.atomic():
                return super().create(validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'movie': 'Этот фильм уже в избранном.'}
            ) from None

    def update(self, instance, validated_data):
        try:
            with transaction.atomic():
                return super().update(instance, validated_data)
        except IntegrityError:
            raise serializers.ValidationError(
                {'movie': 'Этот фильм уже в избранном.'}
            ) from None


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
