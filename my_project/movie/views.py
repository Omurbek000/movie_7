from rest_framework import viewsets, generics, permissions, status
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.exceptions import ValidationError
from rest_framework_simplejwt.views import TokenObtainPairView
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.exceptions import TokenError
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework.filters import OrderingFilter, SearchFilter

from .models import (Profile, Country, Director, Actor, Genre, Movie,
                     MovieLanguage, Moments, Rating, Favorite, FavoriteMovie, History)
from .serializers import (UserSerializer, LoginSerializer, ProfileSerializer,
                          CountrySerializer, CountryDetailSerializer,
                          DirectorSerializer, ActorSerializer, GenreSerializer,
                          MovieListSerializer, MovieDetailSerializer,
                          MovieLanguageSerializer, MomentsSerializer,
                          RatingSerializer, FavoriteSerializer,
                          FavoriteMovieSerializer, HistorySerializer)
from .filter import MovieFilter, ActorFilter
from .paginations import MoviePagination
from .permissions import CheckStatus, IsOwnerOrReadOnly


# ==================== АУТЕНТИФИКАЦИЯ ====================

class RegisterView(generics.CreateAPIView):
    """POST /register — регистрация нового пользователя, возвращает JWT"""
    serializer_class = UserSerializer
    permission_classes = [permissions.AllowAny]

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data, status=status.HTTP_201_CREATED)


class CustomLoginView(TokenObtainPairView):
    """POST /login — вход по username/password, возвращает access + refresh токены"""
    serializer_class = LoginSerializer
    permission_classes = [permissions.AllowAny]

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

    def post(self, request):
        refresh_token = request.data.get('refresh')
        if not refresh_token:
            return Response({'detail': 'Refresh токен не предоставлен.'},
                            status=status.HTTP_400_BAD_REQUEST)
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
            return Response({'detail': 'Вы успешно вышли.'}, status=status.HTTP_200_OK)
        except TokenError:
            return Response({'detail': 'Недействительный токен.'},
                            status=status.HTTP_400_BAD_REQUEST)


# ==================== ПРОФИЛЬ ====================

class ProfileViewSet(viewsets.ModelViewSet):
    """CRUD профиля текущего пользователя. Другие пользователи не видны.
    Создание профилей доступно только через /register/."""
    serializer_class = ProfileSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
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
    """GET /country/{id}/ — детали страны со списком фильмов"""
    queryset = Country.objects.all()
    serializer_class = CountryDetailSerializer
    permission_classes = [permissions.AllowAny]


class DirectorViewSet(viewsets.ModelViewSet):
    """CRUD режиссёров (только аутентифицированные для записи)"""
    queryset = Director.objects.all()
    serializer_class = DirectorSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class ActorViewSet(viewsets.ModelViewSet):
    """CRUD актёров с поиском и фильтрацией по возрасту"""
    queryset = Actor.objects.all()
    serializer_class = ActorSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]
    pagination_class = MoviePagination
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_class = ActorFilter
    search_fields = ['actor_name']


class GenreViewSet(viewsets.ModelViewSet):
    """CRUD жанров (только аутентифицированные для записи)"""
    queryset = Genre.objects.all()
    serializer_class = GenreSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


# ==================== ФИЛЬМЫ ====================

class MovieListAPIView(generics.ListAPIView):
    """GET /movie/ — список фильмов с фильтрацией, поиском, сортировкой, пагинацией.
    Pro-пользователи видят весь контент, Simple/анонимы — только status_movie='simple'."""
    serializer_class = MovieListSerializer
    filter_backends = [DjangoFilterBackend, OrderingFilter, SearchFilter]
    search_fields = ['movie_name', 'descriptions', 'director__director_name', 'actor__actor_name']
    ordering_fields = ['year', 'movie_time']
    filterset_class = MovieFilter
    pagination_class = MoviePagination
    permission_classes = [permissions.AllowAny]

    def get_queryset(self):
        user = self.request.user
        queryset = Movie.objects.all()
        if not (user.is_authenticated and user.status == 'pro'):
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
            'languages', 'moments', 'ratings__user'
        )


class MovieLanguageViewSet(viewsets.ModelViewSet):
    """CRUD языков/видео фильма"""
    queryset = MovieLanguage.objects.all()
    serializer_class = MovieLanguageSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


class MomentsViewSet(viewsets.ModelViewSet):
    """CRUD кадров фильма"""
    queryset = Moments.objects.all()
    serializer_class = MomentsSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly]


# ==================== РЕЙТИНГ ====================

class RatingViewSet(viewsets.ModelViewSet):
    """CRUD отзывов/оценок. Только аутентифицированные для записи.
    Изменять/удалять отзыв может только его автор (IsOwnerOrReadOnly)."""
    queryset = Rating.objects.all()
    serializer_class = RatingSerializer
    permission_classes = [permissions.IsAuthenticatedOrReadOnly, IsOwnerOrReadOnly]

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


# ==================== ИЗБРАННОЕ ====================

class FavoriteViewSet(viewsets.ModelViewSet):
    """Списки избранного. Только свои."""
    serializer_class = FavoriteSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return Favorite.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)


class FavoriteMovieViewSet(viewsets.ModelViewSet):
    """Фильмы в избранном. CRUD. Избранное всегда привязывается к текущему пользователю."""
    serializer_class = FavoriteMovieSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return FavoriteMovie.objects.filter(favorite__user=self.request.user)

    def perform_create(self, serializer):
        favorite, _ = Favorite.objects.get_or_create(user=self.request.user)
        serializer.save(favorite=favorite)


# ==================== ИСТОРИЯ ====================

class HistoryViewSet(viewsets.ModelViewSet):
    """История просмотров. Только свои записи."""
    serializer_class = HistorySerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):
        return History.objects.filter(user=self.request.user)

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)
