from typing import cast

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import send_mail
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Q
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status, viewsets
from rest_framework.authentication import SessionAuthentication
from rest_framework.exceptions import ValidationError
from rest_framework.filters import OrderingFilter, SearchFilter
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from .filter import ActorFilter, MovieFilter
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
    Profile,
    Rating,
)
from .paginations import MoviePagination
from .permissions import CheckStatus, IsAdminOrReadOnly, IsOwnerOrReadOnly, has_pro_access
from .serializers import (
    ActorSerializer,
    CountryDetailSerializer,
    CountrySerializer,
    DirectorSerializer,
    FavoriteMovieSerializer,
    FavoriteSerializer,
    GenreSerializer,
    HistorySerializer,
    LoginSerializer,
    LogoutSerializer,
    MomentsSerializer,
    MovieDetailSerializer,
    MovieLanguageSerializer,
    MovieListSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
    ProfileSerializer,
    RatingSerializer,
    SocialTokenSerializer,
    UserSerializer,
)
from .throttles import WriteScopedRateThrottle

# ==================== АУТЕНТИФИКАЦИЯ ====================

class RegisterView(generics.CreateAPIView):
    """POST /register — регистрация нового пользователя, возвращает JWT"""
    serializer_class = UserSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CustomLoginView(TokenObtainPairView):
    """POST /login — вход по username/password, возвращает access + refresh токены"""
    serializer_class = LoginSerializer
    permission_classes = (permissions.AllowAny,)  # type: ignore[assignment]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'

    def post(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except ValidationError:
            return Response({'detail': 'Неверные учетные данные'}, status=status.HTTP_401_UNAUTHORIZED)
        return Response(serializer.data, status=status.HTTP_200_OK)


class LogoutView(APIView):
    """POST /logout — blacklist refresh-токена (выход из системы)"""
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        serializer = LogoutSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Вы успешно вышли.'}, status=status.HTTP_200_OK)


class SocialTokenView(APIView):
    """POST /token/social — обмен Django-сессии (после OAuth Google/GitHub
    через allauth) на пару JWT. Требует session cookie и CSRF-токен."""
    permission_classes = [permissions.IsAuthenticated]
    authentication_classes = [JWTAuthentication, SessionAuthentication]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'auth'
    serializer_class = SocialTokenSerializer

    @extend_schema(request=None, responses=SocialTokenSerializer)
    def post(self, request):
        user = request.user
        refresh = RefreshToken.for_user(user)
        serializer = SocialTokenSerializer({
            'user': user,
            'access': str(refresh.access_token),
            'refresh': str(refresh),
        })
        return Response(serializer.data, status=status.HTTP_200_OK)


class PasswordChangeView(APIView):
    """POST /password/change — смена пароля (только для авторизованных).
    После смены все refresh-токены пользователя отзываются."""
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password'
    serializer_class = PasswordChangeSerializer

    def post(self, request):
        serializer = PasswordChangeSerializer(
            data=request.data, context={'request': request}
        )
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Пароль успешно изменён.'},
                        status=status.HTTP_200_OK)


class PasswordResetRequestView(APIView):
    """POST /password/reset — отправляет письмо с uid и token для сброса пароля.
    Ответ одинаковый для существующего и неизвестного email."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password'
    serializer_class = PasswordResetRequestSerializer

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        email = serializer.validated_data['email']
        users = Profile.objects.filter(email__iexact=email, is_active=True)
        for user in users:
            uid = urlsafe_base64_encode(force_bytes(user.pk))
            token = default_token_generator.make_token(user)
            send_mail(
                subject='Сброс пароля Movie Platform',
                message=(
                    'Здравствуйте!\n\n'
                    'Вы запросили сброс пароля на Movie Platform.\n'
                    f'uid: {uid}\n'
                    f'token: {token}\n\n'
                    'Отправьте POST /en/password/reset/confirm/ с полями '
                    'uid, token и new_password.\n'
                    'Если вы не запрашивали сброс, проигнорируйте это письмо.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=False,
            )
        return Response(
            {'detail': 'Если аккаунт с таким email существует, письмо отправлено.'},
            status=status.HTTP_200_OK,
        )


class PasswordResetConfirmView(APIView):
    """POST /password/reset/confirm — устанавливает новый пароль по uid + token.
    После сброса все refresh-токены пользователя отзываются."""
    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'password'
    serializer_class = PasswordResetConfirmSerializer

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Пароль успешно сброшен.'},
                        status=status.HTTP_200_OK)


# ==================== ПРОФИЛЬ ====================

class ProfileViewSet(viewsets.ModelViewSet):
    """CRUD профиля текущего пользователя. Другие пользователи не видны.
    Создание профилей доступно только через /register/."""
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = 'upload'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Profile.objects.none()
        user = cast(Profile, self.request.user)
        return Profile.objects.filter(id=user.id)

    def create(self, request, *args, **kwargs):
        return Response({'detail': 'Регистрация доступна только через /register/.'},
                        status=status.HTTP_405_METHOD_NOT_ALLOWED)


# ==================== СПРАВОЧНИКИ (read-only для всех) ====================

class CountryAPIView(generics.ListAPIView):
    """GET /country/ — список всех стран"""
    queryset = Country.objects.all()
    serializer_class = CountrySerializer
    permission_classes = [permissions.AllowAny]


class CountryDetailAPIView(generics.RetrieveAPIView):
    """GET /country/{id}/ — детали страны с пагинированным списком фильмов.
    Pro-фильмы скрыты от Simple и анонимов."""
    queryset = Country.objects.all()
    serializer_class = CountryDetailSerializer
    permission_classes = [permissions.AllowAny]


class DirectorViewSet(viewsets.ModelViewSet):
    """CRUD режиссёров (запись — только staff)"""
    queryset = Director.objects.all()
    serializer_class = DirectorSerializer
    permission_classes = [IsAdminOrReadOnly]


class ActorViewSet(viewsets.ModelViewSet):
    """CRUD актёров с поиском и фильтрацией по вычисляемому возрасту (запись — только staff)"""
    queryset = Actor.objects.all()
    serializer_class = ActorSerializer
    permission_classes = [IsAdminOrReadOnly]
    pagination_class = MoviePagination
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_class = ActorFilter
    search_fields = ['actor_name']


class GenreViewSet(viewsets.ModelViewSet):
    """CRUD жанров (запись — только staff)"""
    queryset = Genre.objects.all()
    serializer_class = GenreSerializer
    permission_classes = [IsAdminOrReadOnly]


# ==================== ФИЛЬМЫ ====================

class MovieListAPIView(generics.ListAPIView):
    """GET /movie/ — список фильмов с фильтрацией, поиском, сортировкой, пагинацией.
    Pro-пользователи и staff видят весь контент, Simple/анонимы — только status_movie='simple'."""
    serializer_class = MovieListSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    search_fields = ['movie_name', 'descriptions', 'director__director_name', 'actor__actor_name']
    ordering_fields = ['year', 'movie_time']
    filterset_class = MovieFilter
    pagination_class = MoviePagination
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        queryset = Movie.objects.all()
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(status_movie='simple')
        return queryset.prefetch_related('country', 'genre')


class MovieDetailAPIView(generics.RetrieveAPIView):
    """GET /movie/{id}/ — детальная информация о фильме.
    Контент для Pro доступен только Pro-пользователям (CheckStatus)."""
    queryset = Movie.objects.all()
    serializer_class = MovieDetailSerializer
    permission_classes = [permissions.AllowAny, CheckStatus]

    def get_queryset(self):
        return Movie.objects.annotate(
            annotated_avg_rating=Avg(
                'ratings__stars', filter=Q(ratings__parent__isnull=True)
            ),
            annotated_count_people=Count(
                'ratings', filter=Q(ratings__parent__isnull=True)
            ),
        ).prefetch_related(
            'country', 'genre', 'director', 'actor',
            'languages__movie', 'moments__movie'
        )


class MovieLanguageViewSet(viewsets.ModelViewSet):
    """CRUD языков/видео фильма (запись — только staff).
    Pro-видео скрыто от Simple и анонимов."""
    serializer_class = MovieLanguageSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return MovieLanguage.objects.none()
        queryset = MovieLanguage.objects.select_related('movie')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset


class MomentsViewSet(viewsets.ModelViewSet):
    """CRUD кадров фильма (запись — только staff).
    Кадры Pro-фильмов скрыты от Simple и анонимов."""
    serializer_class = MomentsSerializer
    permission_classes = [IsAdminOrReadOnly]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Moments.objects.none()
        queryset = Moments.objects.select_related('movie')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset


# ==================== РЕЙТИНГ ====================

class RatingViewSet(viewsets.ModelViewSet):
    """CRUD отзывов/оценок. Только аутентифицированные для записи.
    Изменять/удалять отзыв может только его автор (IsOwnerOrReadOnly).
    Оценки Pro-фильмов скрыты от Simple и анонимов."""
    serializer_class = RatingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = 'rating'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Rating.objects.none()
        queryset = Rating.objects.select_related('user', 'movie')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# ==================== ИЗБРАННОЕ ====================

def get_or_create_favorite(user):
    """Возвращает список избранного пользователя, устойчиво к гонке на OneToOne."""
    try:
        with transaction.atomic():
            return Favorite.objects.get_or_create(user=user)
    except IntegrityError:
        return Favorite.objects.get(user=user), False


class FavoriteViewSet(viewsets.ModelViewSet):
    """Списки избранного. Только свои. POST идемпотентен."""
    serializer_class = FavoriteSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = 'favorite'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Favorite.objects.none()
        user = cast(Profile, self.request.user)
        return Favorite.objects.filter(user=user)

    def create(self, request, *args, **kwargs):
        favorite, created = get_or_create_favorite(request.user)
        serializer = self.get_serializer(favorite)
        status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(serializer.data, status=status_code)


class FavoriteMovieViewSet(viewsets.ModelViewSet):
    """Фильмы в избранном. CRUD. Избранное всегда привязывается к текущему пользователю.
    Pro-фильмы скрыты от Simple-пользователей."""
    serializer_class = FavoriteMovieSerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = 'favorite'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return FavoriteMovie.objects.none()
        user = cast(Profile, self.request.user)
        queryset = FavoriteMovie.objects.filter(
            favorite__user=user
        ).select_related('movie')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset

    def perform_create(self, serializer):
        favorite, _ = get_or_create_favorite(self.request.user)
        serializer.save(favorite=favorite)


# ==================== ИСТОРИЯ ====================

class HistoryViewSet(viewsets.ModelViewSet):
    """История просмотров. Только свои записи.
    Pro-фильмы скрыты от Simple-пользователей."""
    serializer_class = HistorySerializer
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [WriteScopedRateThrottle]
    throttle_scope = 'history'

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return History.objects.none()
        user = cast(Profile, self.request.user)
        queryset = History.objects.filter(
            user=user
        ).select_related('movie').prefetch_related('movie__country', 'movie__genre')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
