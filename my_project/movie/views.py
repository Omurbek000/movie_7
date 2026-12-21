from rest_framework import viewsets, generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework.throttling import ScopedRateThrottle
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter, SearchFilter

from .models import (Profile, Country, Director, Actor, Genre, Movie,
                     MovieLanguage, Moments, Rating, Favorite, FavoriteMovie, History)
from .serializers import (UserSerializer, LoginSerializer, LogoutSerializer,
                          ProfileSerializer, CountrySerializer,
                          CountryDetailSerializer, DirectorSerializer,
                          ActorSerializer, GenreSerializer, MovieListSerializer,
                          MovieDetailSerializer, MovieLanguageSerializer,
                          MomentsSerializer, RatingSerializer,
                          FavoriteSerializer, FavoriteMovieSerializer,
                          HistorySerializer)
from .filter import MovieFilter, ActorFilter
from .paginations import MoviePagination
from .permissions import (CheckStatus, IsAdminOrReadOnly, IsOwnerOrReadOnly,
                          has_pro_access)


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
    permission_classes = [permissions.AllowAny]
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
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({'detail': 'Вы успешно вышли.'}, status=status.HTTP_200_OK)


# ==================== ПРОФИЛЬ ====================

class ProfileViewSet(viewsets.ModelViewSet):
    """CRUD профиля текущего пользователя. Другие пользователи не видны.
    Создание профилей доступно только через /register/."""
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Profile.objects.none()
        return Profile.objects.filter(id=self.request.user.id)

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
    """GET /country/{id}/ — детали страны со списком фильмов.
    Pro-фильмы скрыты от Simple и анонимов."""
    serializer_class = CountryDetailSerializer
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        return Country.objects.prefetch_related(
            'countries__country', 'countries__genre'
        )


class DirectorViewSet(viewsets.ModelViewSet):
    """CRUD режиссёров (запись — только staff)"""
    queryset = Director.objects.all()
    serializer_class = DirectorSerializer
    permission_classes = [IsAdminOrReadOnly]


class ActorViewSet(viewsets.ModelViewSet):
    """CRUD актёров с поиском и фильтрацией по возрасту (запись — только staff)"""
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
        return Movie.objects.all().prefetch_related(
            'country', 'genre', 'director', 'actor',
            'languages__movie', 'moments__movie', 'ratings__user'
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

class FavoriteViewSet(viewsets.ModelViewSet):
    """Списки избранного. Только свои. POST идемпотентен."""
    serializer_class = FavoriteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return Favorite.objects.none()
        return Favorite.objects.filter(user=self.request.user)

    def create(self, request, *args, **kwargs):
        favorite, created = Favorite.objects.get_or_create(user=request.user)
        serializer = self.get_serializer(favorite)
        status_code = status.HTTP_201_CREATED if created else status.HTTP_200_OK
        return Response(serializer.data, status=status_code)


class FavoriteMovieViewSet(viewsets.ModelViewSet):
    """Фильмы в избранном. CRUD. Избранное всегда привязывается к текущему пользователю.
    Pro-фильмы скрыты от Simple-пользователей."""
    serializer_class = FavoriteMovieSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return FavoriteMovie.objects.none()
        queryset = FavoriteMovie.objects.filter(
            favorite__user=self.request.user
        ).select_related('movie')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset

    def perform_create(self, serializer):
        favorite, _ = Favorite.objects.get_or_create(user=self.request.user)
        serializer.save(favorite=favorite)


# ==================== ИСТОРИЯ ====================

class HistoryViewSet(viewsets.ModelViewSet):
    """История просмотров. Только свои записи.
    Pro-фильмы скрыты от Simple-пользователей."""
    serializer_class = HistorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        if getattr(self, 'swagger_fake_view', False):
            return History.objects.none()
        queryset = History.objects.filter(
            user=self.request.user
        ).select_related('movie').prefetch_related('movie__country', 'movie__genre')
        if not has_pro_access(self.request.user):
            queryset = queryset.filter(movie__status_movie='simple')
        return queryset

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
