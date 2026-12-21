<div align="center">

# 🎬 Movie Platform API

**Полнофункциональный REST API для платформы фильмов**

---

[![Django](https://img.shields.io/badge/Django-5.2.20-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![DRF](https://img.shields.io/badge/DRF-3.18.3-A30000?style=for-the-badge&logo=python&logoColor=white)](https://www.django-rest-framework.org/)
[![JWT](https://img.shields.io/badge/JWT-SimpleJWT-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white)](https://django-rest-framework-simplejwt.readthedocs.io/)
[![Swagger](https://img.shields.io/badge/Swagger-UI-85EA2D?style=for-the-badge&logo=openapiinitiative&logoColor=black)](http://localhost:8000/en/docs/)

[![Tests](https://img.shields.io/badge/Tests-96%20✅-44CC11?style=for-the-badge)](#-тесты)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](#)

</div>

---

## 🎬 Презентация

Обязательно посмотри интерактивную презентацию проекта — зимний 3D-мир на **React + Three.js**:

```
7_react.html
```

Просто открой файл в браузере и листай вниз 🚀

---

## 📋 Содержание

- [🚀 Возможности](#-возможности)
- [⚡ Быстрый старт](#-быстрый-старт)
- [📡 API Эндпоинты](#-api-эндпоинты)
- [🔐 Аутентификация](#-аутентификация)
- [🌍 Переводы](#-переводы)
- [🔍 Фильтрация и поиск](#-фильтрация-и-поиск)
- [🧪 Тесты](#-тесты)
- [📁 Структура проекта](#-структура-проекта)

---

## 🚀 Возможности

| Функция | Описание |
|---------|----------|
| 🔑 **JWT Аутентификация** | Регистрация, вход, выход, blacklist токенов |
| 🎭 **Соцсети** | Google, GitHub через django-allauth (провайдер настраивается в админке) |
| 🌍 **Мультиязычность** | 3 языка: English, Русский, Кыргызча |
| 📄 **Swagger Docs** | Автоматическая документация API |
| 🔍 **Фильтрация** | По жанру, году, стране, режиссёру, актёру |
| 📖 **Поиск** | По названию фильма, описанию, имени режиссёра/актёра |
| 📑 **Пагинация** | Настраиваемая пагинация списков |
| ⭐ **Рейтинги** | Оценки от 1 до 10 с комментариями |
| ❤️ **Избранное** | Персональные списки избранных фильмов |
| 📊 **История** | Отслеживание просмотренных фильмов (много записей) |
| 🛡️ **Permissions** | Pro/Simple статусы; запись каталога — только staff |
| 🚦 **Rate limit** | Ограничение попыток на login/register |
| 🐘 **PostgreSQL** | Опционально через env (SQLite по умолчанию) |
| 🎨 **Admin** | Полная админ-панель с инлайнами |

---

## ⚡ Быстрый старт

### 1. Клонирование и установка

```bash
git clone https://github.com/yourusername/movie_7.git
cd movie_7/my_project

# Создание виртуального окружения
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # Linux/Mac

# Установка зависимостей
pip install -r ../requirements.txt
```

### 2. Настройка окружения

```bash
# Скопируйте пример и заполните значения
copy .env.example .env          # Windows
# cp .env.example .env          # Linux/Mac
```

Откройте `.env` и задайте `SECRET_KEY` (случайная строка от 50 символов).
Для разработки оставьте `DEBUG=True`. Для production — `DEBUG=False`
(HTTPS/HSTS/secure-cookies включатся автоматически, см. раздел Production).

### 3. Запуск

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### 4. Откройте

| Страница | URL |
|----------|-----|
| 🎬 API (EN) | http://localhost:8000/en/movie/ |
| 📄 Swagger | http://localhost:8000/en/docs/ |
| 🎛️ Admin | http://localhost:8000/en/admin/ |

---

## 📡 API Эндпоинты

### Аутентификация

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `POST` | `/en/register/` | Регистрация | ❌ |
| `POST` | `/en/login/` | Вход | ❌ |
| `POST` | `/en/token/refresh/` | Обновить access-токен | ❌ |
| `POST` | `/en/logout/` | Выход | ✅ |

### Фильмы

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/movie/` | Список фильмов | ❌ |
| `GET` | `/en/movie/{id}/` | Детали фильма | ❌ |

> Pro-фильмы (`status_movie='pro'`) доступны только Pro-пользователям и staff.
> Simple и анонимы видят только простые фильмы во всех endpoint'ах:
> `/movie/`, `/movie_language/`, `/moment/`, `/country/{id}/`, `/rating/`, `/history/`, `/favorite_movie/`.
> Попытка оценить Pro-фильм или добавить его в историю/избранное из Simple-аккаунта возвращает `400`.
> Pro-видео и кадры (`/movie_language/`, `/moment/`) отдаются как signed URL с `?token=...`;
> токен живёт `PROTECTED_MEDIA_URL_TTL` секунд (по умолчанию 3600) и привязан к пути файла.

### Актёры и Режиссёры

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/actor/` | Список актёров | ❌ |
| `POST` | `/en/actor/` | Создать актёра | ✅ |
| `GET` | `/en/director/` | Список режиссёров | ❌ |
| `POST` | `/en/director/` | Создать режиссёра | ✅ |

### Справочники

| Метод | URL | Описание |
|-------|-----|----------|
| `GET` | `/en/genre/` | Жанры |
| `GET` | `/en/country/` | Страны |
| `GET` | `/en/country/{id}/` | Страна + фильмы |

### Пользователь

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/user/{id}/` | Мой профиль | ✅ |
| `PATCH` | `/en/user/{id}/` | Обновить профиль | ✅ |
| `POST` | `/en/rating/` | Оставить отзыв | ✅ |
| `POST` | `/en/favorite/` | Добавить в избранное | ✅ |
| `GET` | `/en/history/` | История просмотров | ✅ |

---

## 🔐 Аутентификация

> `login` и `register` ограничены rate-limit'ом (`AUTH_THROTTLE_RATE`, по умолчанию `20/min`).
> Поле `status` при регистрации игнорируется — выдать Pro может только администратор.
> Access-токен живёт 5 минут; новый получается через `POST /en/token/refresh/`.

### Регистрация

```bash
curl -X POST http://localhost:8000/en/register/ \
  -H "Content-Type: application/json" \
  -d '{
    "username": "user1",
    "email": "user@example.com",
    "password": "strongpass123",
    "first_name": "Иван",
    "last_name": "Петров"
  }'
```

**Ответ:**
```json
{
  "user": {
    "id": 1,
    "username": "user1",
    "email": "user@example.com"
  },
  "access": "eyJhbGciOiJIUzI1NiIs...",
  "refresh": "eyJhbGciOiJIUzI1NiIs..."
}
```

### Использование токена

```bash
curl http://localhost:8000/en/movie/ \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIs..."
```

### Обновление токена

```bash
curl -X POST http://localhost:8000/en/token/refresh/ \
  -H "Content-Type: application/json" \
  -d '{"refresh": "eyJhbGciOiJIUzI1NiIs..."}'
```

**Ответ:** `{"access": "eyJhbGciOiJIUzI1NiIs..."}`. Если refresh был отозван через `/logout/`, вернётся `401`.

---

## 🚀 Production

1. В `.env`: `DEBUG=False`, надёжный `SECRET_KEY`, реальные `ALLOWED_HOSTS` и `CORS_ALLOWED_ORIGINS`.
2. PostgreSQL: задайте `POSTGRES_DB/USER/PASSWORD/HOST/PORT` (без `POSTGRES_DB` используется SQLite).
3. `python manage.py migrate` и `python manage.py collectstatic --noinput`.
4. Запуск: `gunicorn my_project.wsgi:application` (WSGI-сервер).
5. **Не отдавайте `media/` напрямую через nginx** — иначе Pro-видео/кадры утекут по прямым URL.
   Все запросы `/media/` должны проходить через Django. Для production включите
   `USE_X_ACCEL_REDIRECT=True` и настройте nginx:

   ```nginx
   location /media/ {
       proxy_pass http://127.0.0.1:8000;
       proxy_set_header Host $host;
       proxy_set_header X-Forwarded-Proto $scheme;
   }

   location /__protected_media__/ {
       internal;
       alias /srv/movie_7/my_project/media/;
   }
   ```

   Без `X-Accel-Redirect` Django отдаёт файлы сам через `FileResponse` — проще, но медленнее.
   Signed URL для Pro-файлов живут `PROTECTED_MEDIA_URL_TTL` секунд (по умолчанию 3600).
6. HTTPS: `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`,
   `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000` (включаются при `DEBUG=False`,
   можно переопределить в env). За прокси — `USE_X_FORWARDED_PROTO=True`.
7. Email: укажите SMTP-параметры в env (по умолчанию письма выводятся в консоль).
8. Соцвходы Google/GitHub требуют создания Social applications в админке allauth.

---

## 🌍 Переводы

API поддерживает **3 языка** через URL-префикс:

| Язык | Префикс | Пример |
|------|---------|--------|
| 🇬🇧 English | `/en/` | `/en/movie/` |
| 🇷🇺 Русский | `/ru/` | `/ru/movie/` |
| 🇰🇬 Кыргызча | `/ky/` | `/ky/movie/` |

### Что переводится

| Модель | Поля |
|--------|------|
| 🎬 Movie | `movie_name`, `descriptions` |
| 🎭 Director | `director_name`, `director_bio` |
| 🎬 Actor | `actor_name`, `actor_bio` |
| 🎵 Genre | `genre_name` |
| 🌍 Country | `country_name` |

### Пример

```bash
# English
GET /en/movie/1/
→ "movie_name": "Interstellar"

# Русский
GET /ru/movie/1/
→ "movie_name": "Интерстеллар"

# Кыргызча
GET /ky/movie/1/
→ "movie_name": "Интерстеллар"
```

---

## 🔍 Фильтрация и поиск

### Фильтры фильмов

| Параметр | Тип | Описание | Пример |
|----------|-----|----------|--------|
| `genre` | ID | Фильтр по жанру | `?genre=1` |
| `country` | ID | Фильтр по стране | `?country=1` |
| `director` | ID | Фильтр по режиссёру | `?director=2` |
| `actor` | ID | Фильтр по актёру | `?actor=3` |
| `year__gt` | Число | Год больше | `?year__gt=2020` |
| `year__lt` | Число | Год меньше | `?year__lt=2025` |
| `year_exact` | Число | Точный год | `?year_exact=2024` |
| `movie_time__gt` | Число | Длительность > мин | `?movie_time__gt=90` |

### Фильтры актёров

| Параметр | Описание | Пример |
|----------|----------|--------|
| `age_gte` | Возраст от | `?age_gte=30` |
| `age_lte` | Возраст до | `?age_lte=50` |

### Поиск

| Параметр | Описание | Пример |
|----------|----------|--------|
| `search` | Поиск по тексту | `?search=Интерстеллар` |

### Сортировка

| Параметр | Описание | Пример |
|----------|----------|--------|
| `ordering` | Сортировка | `?ordering=year` |
| `ordering` | По убыванию | `?ordering=-movie_time` |

### Примеры запросов

```bash
# Боевики после 2020 года
GET /en/movie/?genre=1&year__gt=2020

# Фильмы Нолана
GET /en/movie/?search=Нолан

# Актёры 30-50 лет
GET /en/actor/?age_gte=30&age_lte=50

# Длинные фильмы (>2 часов), отсортированные по году
GET /en/movie/?movie_time__gt=120&ordering=-year
```

---

## 🧪 Тесты

```bash
python manage.py test movie --verbosity=2
```

### Покрытие

| Класс | Тесты | Описание |
|-------|-------|----------|
| `ModelStrTest` | 13 | `__str__` методы моделей |
| `MovieRatingTest` | 3 | Подсчёт рейтинга (только корневые оценки) |
| `RegisterTest` | 3 | Регистрация + запрет `status=pro` |
| `LoginTest` | 3 | Вход в систему |
| `LogoutTest` | 3 | Выход из системы |
| `TokenRefreshTest` | 4 | Обновление access-токена, blacklist |
| `MovieAPITest` | 5 | CRUD фильмов, поиск, фильтры |
| `CountryAPITest` | 2 | API стран |
| `RatingAPITest` | 6 | Рейтинги, дубли, ответы на отзывы |
| `FavoriteAPITest` | 5 | Избранное и идемпотентность |
| `HistoryAPITest` | 3 | История просмотров (несколько записей) |
| `ProfileAPITest` | 2 | Профиль пользователя |
| `DirectorActorGenreAPITest` | 7 | Справочники: запись только staff |
| `ProContentTest` | 7 | Pro/Simple ограничение контента |
| `ProContentLeakTest` | 10 | Pro-контент не утекает через вспомогательные endpoint'ы |
| `ProtectedMediaTest` | 10 | Signed URL, запрет прямого доступа, X-Accel, path traversal |
| `RatingOwnershipTest` | 3 | Только автор меняет свой отзыв |
| `ProfileStatusTest` | 1 | Запрет самоповышения статуса |
| `FavoriteOwnershipTest` | 2 | Избранное привязано к своему аккаунту |
| `PasswordValidationTest` | 1 | Слабые пароли отклоняются |
| `YearFilterTest` | 3 | Фильтры по году |

**Итого: 96 тестов ✅** (покрытие ~98%)

---

## 📁 Структура проекта

```
movie_7/
├── .gitignore
├── requirements.txt
├── README.md
├── 7_react.html                  # Презентация (React + Three.js)
└── my_project/
    ├── manage.py
    ├── .env.example              # Пример переменных окружения
    ├── .env                      # Секреты (не коммитить!)
    ├── my_project/
    │   ├── settings.py           # Настройки Django (env-driven)
    │   ├── urls.py               # /docs/ — Swagger (drf-spectacular)
    │   ├── wsgi.py
    │   └── asgi.py
    └── movie/                    # Основное приложение
        ├── models.py             # Модели: Profile, Movie, Actor...
        ├── serializers.py        # Сериализаторы API
        ├── views.py              # API Views
        ├── urls.py               # URL-маршруты
        ├── admin.py              # Админ-панель
        ├── filter.py             # Фильтры DjangoFilter
        ├── paginations.py        # Пагинация
        ├── permissions.py        # Кастомные права
        ├── translation.py        # Переводы (en/ru/ky)
        ├── tests.py              # 96 тестов
        ├── apps.py
        └── migrations/
            ├── 0001_initial.py
            ├── 0002_*_ky.py     # Миграция для кыргызского
            └── 0003_*_more.py   # История (FK), уникальность оценок/избранного
```

---

## 🛠️ Технологии

| Технология | Версия | Назначение |
|------------|--------|------------|
| Python | 3.12 | Язык программирования |
| Django | 5.2.20 | Web-фреймворк (LTS) |
| DRF | 3.18.3 | REST API |
| SimpleJWT | 5.5.1 | JWT-аутентификация |
| django-allauth | 65.23.1 | Соцсети (Google, GitHub) |
| django-filter | 26.2 | Фильтрация API |
| modeltranslation | 0.20.6 | Мультиязычность |
| drf-spectacular | 0.30.0 | Swagger-документация |
| Pillow | 13.0.0 | Загрузка изображений |
| psycopg | 3.3.10 | PostgreSQL (опционально) |
| WhiteNoise | 6.12.0 | Раздача статики |
| Gunicorn | 27.0.1 | WSGI-сервер |

---

<div align="center">

**Сделано с ❤️ для Movie Platform**

[Наверх ↑](#-movie-platform-api)

</div>
