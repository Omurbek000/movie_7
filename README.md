<div align="center">

# 🎬 Movie Platform API

**Полнофункциональный REST API для платформы фильмов**

---

[![Django](https://img.shields.io/badge/Django-5.2.20-092E20?style=for-the-badge&logo=django&logoColor=white)](https://www.djangoproject.com/)
[![DRF](https://img.shields.io/badge/DRF-3.18.3-A30000?style=for-the-badge&logo=python&logoColor=white)](https://www.django-rest-framework.org/)
[![JWT](https://img.shields.io/badge/JWT-SimpleJWT-000000?style=for-the-badge&logo=jsonwebtokens&logoColor=white)](https://django-rest-framework-simplejwt.readthedocs.io/)
[![Swagger](https://img.shields.io/badge/Swagger-UI-85EA2D?style=for-the-badge&logo=openapiinitiative&logoColor=black)](http://localhost:8000/en/docs/)

[![CI](https://github.com/Omurbek000/movie_7/actions/workflows/ci.yml/badge.svg)](https://github.com/Omurbek000/movie_7/actions/workflows/ci.yml)
[![Tests](https://img.shields.io/badge/Tests-186%20✅-44CC11?style=for-the-badge)](#-тесты)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=for-the-badge&logo=python&logoColor=white)](https://www.python.org/)
[![License](https://img.shields.io/badge/License-MIT-yellow?style=for-the-badge)](LICENSE)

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
| 🎭 **Соцсети** | Google/GitHub через django-allauth (HTML-вход + сессия), затем обмен сессии на JWT для API |
| 🌍 **Мультиязычность** | 3 языка: English, Русский, Кыргызча |
| 📄 **Swagger Docs** | Автоматическая документация API |
| 🔍 **Фильтрация** | По жанру, году, стране, режиссёру, актёру |
| 📖 **Поиск** | По названию фильма, описанию, имени режиссёра/актёра |
| 📑 **Пагинация** | Настраиваемая пагинация списков и вложенных коллекций |
| ⭐ **Рейтинги** | Оценки 1–10, ответы с обязательным текстом (вложенность до 3 уровней, без циклов) |
| ❤️ **Избранное** | Персональные списки избранных фильмов |
| 📊 **История** | Отслеживание просмотренных фильмов (много записей) |
| 🛡️ **Permissions** | Pro/Simple статусы; запись каталога — только staff |
| 🚦 **Rate limit** | Лимиты на login/register, пароли и write-запросы; общий Redis-кэш в production |
| 📦 **Загрузки** | Лимиты размера, формата и разрешения изображений; отдельный лимит и форматы для видео |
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

# Установка зависимостей (lock-файл с проверкой хэшей; включает dev-инструменты)
pip install --require-hashes -r ../requirements-dev.lock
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
| 🏠 Корень | http://localhost:8000/ → `/en/docs/` |
| 🎬 API (EN) | http://localhost:8000/en/movie/ |
| 📄 Swagger | http://localhost:8000/en/docs/ |
| 🎛️ Admin | http://localhost:8000/en/admin/ |

---

## 📡 API Эндпоинты

> Корень сайта `/` отвечает `302` с редиректом на `/en/docs/`.

### Аутентификация

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `POST` | `/en/register/` | Регистрация | ❌ |
| `POST` | `/en/login/` | Вход | ❌ |
| `POST` | `/en/token/refresh/` | Обновить access-токен | ❌ |
| `POST` | `/en/token/social/` | Обмен OAuth-сессии (allauth) на JWT | session + CSRF |
| `POST` | `/en/logout/` | Выход | ✅ |
| `POST` | `/en/password/change/` | Смена пароля | ✅ |
| `POST` | `/en/password/reset/` | Запрос письма для сброса пароля | ❌ |
| `POST` | `/en/password/reset/confirm/` | Установка нового пароля по `uid` + `token` | ❌ |

### Фильмы

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/movie/` | Список фильмов | ❌ |
| `GET` | `/en/movie/{id}/` | Детали фильма + пагинированные отзывы (`?page=&page_size=`) | ❌ |

> Pro-фильмы (`status_movie='pro'`) доступны только Pro-пользователям и staff.
> Simple и анонимы видят только простые фильмы во всех endpoint'ах:
> `/movie/`, `/movie_language/`, `/moment/`, `/country/{id}/`, `/rating/`, `/history/`, `/favorite_movie/`.
> Попытка оценить Pro-фильм или добавить его в историю/избранное из Simple-аккаунта возвращает `400`.
> Pro-видео и кадры (`/movie_language/`, `/moment/`) отдаются как signed URL с `?token=...`;
> токен живёт `PROTECTED_MEDIA_URL_TTL` секунд (по умолчанию 3600) и привязан к пути файла.
>
> Вложенные списки `ratings` в `/movie/{id}/` и `countries` в `/country/{id}/` пагинированы:
> `?page=1&page_size=10` (по умолчанию 10, максимум 50), ответ — `{count, next, previous, results}`.
> `movie_language` принимает `language` только `en`/`ru`/`ky`; язык уникален в пределах фильма (дубль → `400`).
> Кадр `/moment/` создаётся только с изображением `movie_moment`.

### Актёры и Режиссёры

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/actor/` | Список актёров | ❌ |
| `POST` | `/en/actor/` | Создать актёра | staff |
| `GET` | `/en/director/` | Список режиссёров | ❌ |
| `POST` | `/en/director/` | Создать режиссёра | staff |

> `staff` — только администратор (`is_staff`); запись в `/actor/`, `/director/`, `/genre/`, `/movie_language/`, `/moment/` (POST/PUT/PATCH/DELETE) доступна только staff.
> При создании/обновлении передаётся дата рождения `actor_birth_date` / `director_birth_date` (`YYYY-MM-DD`).
> Поля `actor_age` / `director_age` вычисляются из даты рождения на текущую дату и доступны только для чтения.
> Дата рождения не может быть в будущем.

### Справочники

| Метод | URL | Описание |
|-------|-----|----------|
| `GET` | `/en/genre/` | Жанры |
| `GET` | `/en/country/` | Страны |
| `GET` | `/en/country/{id}/` | Страна + пагинированные фильмы (`?page=&page_size=`) |

### Языки, видео и кадры

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/movie_language/` | Языки и видео фильмов (Pro — только Pro/staff, signed URL) | ❌ |
| `POST` | `/en/movie_language/` | Добавить язык/видео: `movie`, `language` (`en`/`ru`/`ky`), `video` | staff |
| `PUT`/`PATCH`/`DELETE` | `/en/movie_language/{id}/` | Изменить/удалить язык/видео | staff |
| `GET` | `/en/moment/` | Кадры фильмов (Pro — только Pro/staff, signed URL) | ❌ |
| `POST` | `/en/moment/` | Добавить кадр: `movie`, обязательный `movie_moment` | staff |
| `PUT`/`PATCH`/`DELETE` | `/en/moment/{id}/` | Изменить/удалить кадр | staff |

> Язык уникален в пределах фильма (дубль → `400`). Для Pro-фильмов `video` и `movie_moment` возвращаются как signed URL.

### Пользователь, избранное и история

| Метод | URL | Описание | Авторизация |
|-------|-----|----------|-------------|
| `GET` | `/en/user/{id}/` | Мой профиль | ✅ |
| `PATCH` | `/en/user/{id}/` | Обновить профиль | ✅ |
| `POST` | `/en/rating/` | Оставить отзыв | ✅ |
| `GET` | `/en/favorite/` | Список избранного пользователя | ✅ |
| `POST` | `/en/favorite/` | Получить/создать список избранного (идемпотентно) | ✅ |
| `GET` | `/en/favorite_movie/` | Фильмы в избранном (Pro скрыты от Simple) | ✅ |
| `POST` | `/en/favorite_movie/` | Добавить фильм (`movie`) в своё избранное | ✅ |
| `PATCH`/`DELETE` | `/en/favorite_movie/{id}/` | Изменить/удалить свой избранный фильм | ✅ |
| `GET` | `/en/history/` | История просмотров (Pro скрыты от Simple) | ✅ |

> В `/en/rating/` корневая оценка требует `stars` от 1 до 10 (текст необязателен),
> а ответ требует непустой `text`; `stars` у ответа можно не указывать.
> `/en/favorite/` и `/en/favorite_movie/` всегда привязаны к текущему пользователю;
> `favorite` в `/en/favorite_movie/` только для чтения, повторное добавление фильма → `400`.

---

## 🔐 Аутентификация

> **API использует JWT** (`Authorization: Bearer <access>`). OAuth Google/GitHub — это отдельный HTML/сессионный вход через `django-allauth` (`/en/accounts/...`), а не JSON API; после входа JWT выдаёт `POST /en/token/social/`.
>
> `login` и `register` ограничены rate-limit'ом (`AUTH_THROTTLE_RATE`, по умолчанию `20/min`),
> `password/change` и `password/reset*` — отдельным лимитом (`PASSWORD_THROTTLE_RATE`, `20/min`).
> Write-запросы (`POST`/`PUT`/`PATCH`/`DELETE`) к `/rating/`, `/history/`, `/favorite*` и `/user/{id}/`
> ограничены scope'ами `rating` (`30/min`), `history` (`60/min`), `favorite` (`30/min`) и `upload` (`10/min`);
> лимит считается на пользователя (для анонимов — на IP), `GET`-запросы не ограничиваются, при превышении — `429`.
> В `DEBUG=False` обязателен `REDIS_URL` (общий кэш для всех gunicorn-воркеров), иначе приложение не стартует;
> в `DEBUG=True` без `REDIS_URL` используется LocMem.
> Загрузки: изображения (аватар, постеры, кадры, фото режиссёров/актёров) — только JPEG/PNG/WebP,
> до 5 МБ и 4096×4096 px; видео — MP4/WebM/MOV до 200 МБ. Лимиты задаются env-переменными
> `MAX_IMAGE_UPLOAD_SIZE`, `MAX_IMAGE_WIDTH`, `MAX_IMAGE_HEIGHT`, `MAX_VIDEO_UPLOAD_SIZE`;
> `FILE_UPLOAD_MAX_MEMORY_SIZE` (2.5 МБ) лишь определяет, когда файл буферизуется на диск, а не его максимальный размер.
> Нарушение лимита/формата возвращает `400`, слишком большой запрос в production отсекает nginx (`413`).
> В production для писем сброса пароля обязателен реальный `EMAIL_BACKEND` (см. раздел Production);
> console-backend при `DEBUG=False` запрещён — приложение не стартует.
> Поле `status` при регистрации игнорируется — выдать Pro может только администратор.
> Email необязателен, но если указан — должен быть уникальным без учёта регистра (при регистрации и смене профиля); несколько аккаунтов без email допустимы.
> Access-токен живёт 5 минут; новый получается через `POST /en/token/refresh/`.
> После смены или сброса пароля все refresh-токены пользователя отзываются (blacklist).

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

### Вход через OAuth (Google/GitHub)

OAuth-провайдеры работают через `django-allauth` (HTML-страницы `/en/accounts/...`) и Django-сессии.
Чтобы получить JWT после успешного соцвхода:

1. Пользователь проходит OAuth: `/en/accounts/google/login/` или `/en/accounts/github/login/`
   (провайдеры настраиваются в админке allauth в разделе Social applications).
2. Клиент с cookie сессии вызывает `POST /en/token/social/`, передавая CSRF-токен из cookie
   `csrftoken` в заголовке `X-CSRFToken`.
3. В ответ приходят `user`, `access` и `refresh` — далее API вызывается как обычно,
   с `Authorization: Bearer <access>`.

```bash
curl -X POST http://localhost:8000/en/token/social/ \
  -b cookies.txt -c cookies.txt \
  -H "X-CSRFToken: <csrftoken из cookie>" \
  -H "Referer: http://localhost:8000/"
```

**Ответ:**
```json
{
  "user": {
    "id": 1,
    "username": "user1",
    "email": "user@example.com",
    "first_name": "Иван",
    "last_name": "Петров",
    "status": "simple"
  },
  "access": "eyJhbGciOiJIUzI1NiIs...",
  "refresh": "eyJhbGciOiJIUzI1NiIs..."
}
```

Без сессии endpoint возвращает `401`; при включённой CSRF-проверке без `X-CSRFToken` — `403`.

### Смена пароля

```bash
curl -X POST http://localhost:8000/en/password/change/ \
  -H "Authorization: Bearer eyJhbGciOiJIUzI1NiIs..." \
  -H "Content-Type: application/json" \
  -d '{"old_password": "strongpass123", "new_password": "newstrongpass456"}'
```

**Ответ:** `{"detail": "Пароль успешно изменён."}`. Неверный `old_password`, слабый новый пароль
или совпадение с текущим — `400`. Новый пароль проверяется стандартными валидаторами Django.

### Сброс пароля

1. Запросить письмо (одинаковый ответ `200` для существующего и неизвестного email —
   защита от перечисления пользователей):

```bash
curl -X POST http://localhost:8000/en/password/reset/ \
  -H "Content-Type: application/json" \
  -d '{"email": "user@example.com"}'
```

**Ответ:** `{"detail": "Если аккаунт с таким email существует, письмо отправлено."}`.
В письме приходят `uid` и `token` (одноразовые, привязаны к текущему паролю).

2. Установить новый пароль:

```bash
curl -X POST http://localhost:8000/en/password/reset/confirm/ \
  -H "Content-Type: application/json" \
  -d '{"uid": "...", "token": "...", "new_password": "newstrongpass456"}'
```

**Ответ:** `{"detail": "Пароль успешно сброшен."}`. Неверный/просроченный/использованный
`uid` или `token` и слабый пароль — `400`. После успешного сброса все refresh-токены отзываются.

---

## 🚀 Production

1. В `.env`: `DEBUG=False`, надёжный `SECRET_KEY`, реальные `ALLOWED_HOSTS`, `CORS_ALLOWED_ORIGINS` (при `DEBUG=False` dev-origin'ы не подставляются — задайте origins фронтенда явно), `CSRF_TRUSTED_ORIGINS` (при необходимости, origins со схемой), `REDIS_URL` (обязателен для общего rate-limit между воркерами; без него старт с `DEBUG=False` падает с `ImproperlyConfigured`) и SMTP-параметры для писем (см. п. 7 — без них старт с `DEBUG=False` тоже невозможен). При необходимости скорректируйте лимиты загрузок: `MAX_IMAGE_UPLOAD_SIZE`, `MAX_IMAGE_WIDTH`, `MAX_IMAGE_HEIGHT`, `MAX_VIDEO_UPLOAD_SIZE`.
2. PostgreSQL: задайте `POSTGRES_DB/USER/PASSWORD/HOST/PORT` (без `POSTGRES_DB` используется SQLite).
3. Установите production-зависимости `pip install --require-hashes -r requirements.lock`, затем `python manage.py migrate` и `python manage.py collectstatic --noinput`.
4. Запуск: `gunicorn my_project.wsgi:application` (WSGI-сервер).
5. **Не отдавайте `media/` напрямую через nginx** — иначе Pro-видео/кадры утекут по прямым URL.
   Все запросы `/media/` должны проходить через Django. Для production включите
   `USE_X_ACCEL_REDIRECT=True` и настройте nginx:

   ```nginx
   # Чуть больше MAX_VIDEO_UPLOAD_SIZE (200 МБ) + запас на multipart-заголовки.
   # Если увеличиваете MAX_VIDEO_UPLOAD_SIZE, поднимите и это значение.
   client_max_body_size 210m;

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

   `proxy_set_header X-Forwarded-Proto $scheme;` должен быть на всех proxy-локациях:
   nginx перезаписывает присланный клиентом заголовок, поэтому доверять
   `SECURE_PROXY_SSL_HEADER` можно только за таким прокси.

   Без `X-Accel-Redirect` Django отдаёт файлы сам через `FileResponse` — проще, но медленнее.
   Signed URL для Pro-файлов живут `PROTECTED_MEDIA_URL_TTL` секунд (по умолчанию 3600).
   `client_max_body_size` отсекает слишком большие запросы на уровне nginx (`413`) ещё до Django;
   лимиты изображений/видео (размер, формат, разрешение) дополнительно проверяют валидаторы API и админки.
6. HTTPS: `SECURE_SSL_REDIRECT=True`, `SESSION_COOKIE_SECURE=True`,
   `CSRF_COOKIE_SECURE=True`, `SECURE_HSTS_SECONDS=31536000` (включаются при `DEBUG=False`,
   можно переопределить в env). `USE_X_FORWARDED_PROTO=True` включайте **только** за прокси,
   который перезаписывает `X-Forwarded-Proto` (как `proxy_set_header X-Forwarded-Proto $scheme;`
   в примере nginx выше): иначе клиент сможет подменить заголовок и обойти HTTPS-проверки.
7. Email: при `DEBUG=False` `EMAIL_BACKEND` обязателен — без него, а также с `console`/`locmem`/`filebased`/`dummy` приложение падает на старте с `ImproperlyConfigured`. Для SMTP задайте:
   `EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend`, `EMAIL_HOST`, `DEFAULT_FROM_EMAIL`, при необходимости `EMAIL_PORT` (например, 587), `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS=True`.
   В `DEBUG=True` по умолчанию используется console-backend, письма выводятся в консоль.
8. Соцвходы Google/GitHub требуют создания Social applications в админке allauth;
   после OAuth-сессии JWT выдаёт `POST /en/token/social/`.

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

`year` — целочисленный год (`PositiveSmallIntegerField`); в списке и деталях фильма отдаётся числом, например `2024`.

### Фильтры актёров

| Параметр | Описание | Пример |
|----------|----------|--------|
| `actor_age` | Точный возраст | `?actor_age=30` |
| `age_gte` | Возраст от | `?age_gte=30` |
| `age_lte` | Возраст до | `?age_lte=50` |

Возраст вычисляется из `actor_birth_date` на текущую дату; фильтры учитывают день рождения и 29 февраля.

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

# Вторая страница вложенных отзывов фильма
GET /en/movie/1/?page=2&page_size=5

# Вторая страница вложенных фильмов страны
GET /en/country/1/?page=2&page_size=5
```

---

## 🧪 Тесты

```bash
python manage.py test movie --verbosity=2
```

Базовый прогон на SQLite + LocMem: **178 passed, 8 skipped** — интеграционные тесты
PostgreSQL/Redis помечены `skipUnless`. Полный прогон (**186/186**) с PostgreSQL 16 и Redis 7:

```bash
POSTGRES_DB=movie_test POSTGRES_USER=postgres POSTGRES_PASSWORD=postgres \
POSTGRES_HOST=127.0.0.1 POSTGRES_PORT=5432 REDIS_URL=redis://127.0.0.1:6379/1 \
python manage.py test movie --verbosity=2
```

### Линтеры и проверки

```bash
# из корня репозитория
ruff check .

# пересборка lock-файлов после изменения зависимостей
python -m piptools compile --generate-hashes --strip-extras --output-file requirements.lock requirements.txt
python -m piptools compile --generate-hashes --strip-extras --allow-unsafe --output-file requirements-dev.lock requirements-dev.txt

# из my_project (используются .env или переменные окружения)
mypy .
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py spectacular --validate
```

GitHub Actions (`.github/workflows/ci.yml`) на push в `main` и pull request запускает два job'а
с установкой `requirements-dev.lock` через `--require-hashes`: `test` на SQLite + LocMem
(`ruff`, `mypy`, Django-проверки, миграции, валидация OpenAPI, тесты) и `integration`
с сервисами PostgreSQL 16 и Redis 7 — полные 186 тестов и покрытие
(`coverage report --fail-under=95`).

### Покрытие

| Класс | Тесты | Описание |
|-------|-------|----------|
| `ModelStrTest` | 13 | `__str__` методы моделей |
| `MovieRatingTest` | 3 | Подсчёт рейтинга (только корневые оценки) |
| `RegisterTest` | 7 | Регистрация, запрет `status=pro`, уникальность email (регистр не важен) и DB-constraint |
| `LoginTest` | 3 | Вход в систему |
| `LogoutTest` | 4 | Выход из системы, запрет отзыва чужого refresh-токена |
| `TokenRefreshTest` | 4 | Обновление access-токена, blacklist |
| `SocialTokenTest` | 4 | Обмен OAuth-сессии на JWT, CSRF, неавторизованный доступ |
| `PasswordChangeTest` | 5 | Смена пароля, валидация, отзыв refresh-токенов |
| `PasswordResetTest` | 6 | Сброс пароля: письмо, uid/token, одноразовость, отзыв токенов |
| `SettingsFailFastTest` | 6 | Production fail-fast: `EMAIL_BACKEND`, запрет dev-backends, SMTP-параметры |
| `SecuritySettingsTest` | 3 | CORS/CSRF/proxy: безопасные production-дефолты и явные env-настройки |
| `MovieAPITest` | 5 | CRUD фильмов, поиск, фильтры |
| `CountryAPITest` | 2 | API стран |
| `NestedPaginationQueryTest` | 5 | Пагинация вложенных фильмов/отзывов, query-count тесты, аннотации рейтинга в админке |
| `RatingAPITest` | 12 | Рейтинги, дубли, ответы, валидация текста/звёзд, запрет self/циклов и глубины > 3 |
| `FavoriteAPITest` | 5 | Избранное и идемпотентность |
| `UniquenessRaceTest` | 7 | Гонки уникальности: `IntegrityError` → `400`/`200`, транзакция остаётся рабочей |
| `WriteThrottleTest` | 5 | Лимиты `rating`/`history`/`favorite`/`upload`, `429`, чтение не ограничено |
| `UploadLimitsTest` | 12 | Лимиты загрузок: размер, формат (Pillow/расширение), разрешение изображений и видео |
| `HistoryAPITest` | 4 | История просмотров (несколько записей), индекс `(user, viewed_at)` |
| `ProfileAPITest` | 5 | Профиль пользователя: `date_joined` вместо дублирующего `data_registered`, смена email и запрет дублей |
| `DirectorActorGenreAPITest` | 9 | Справочники: запись только staff, choices/уникальность языков, обязательный кадр |
| `ProContentTest` | 7 | Pro/Simple ограничение контента |
| `ProContentLeakTest` | 10 | Pro-контент не утекает через вспомогательные endpoint'ы |
| `ProtectedMediaTest` | 10 | Signed URL, запрет прямого доступа, X-Accel, path traversal |
| `RatingOwnershipTest` | 3 | Только автор меняет свой отзыв |
| `ProfileStatusTest` | 1 | Запрет самоповышения статуса |
| `FavoriteOwnershipTest` | 2 | Избранное привязано к своему аккаунту |
| `PasswordValidationTest` | 1 | Слабые пароли отклоняются |
| `YearFilterTest` | 4 | Фильтры по целочисленному году; формат `year` в списке и деталях |
| `AgeComputationTest` | 4 | Дата рождения, вычисляемый возраст, read-only `age`, запрет будущей даты |
| `ActorAgeFilterTest` | 2 | Фильтры возраста по дате рождения, включая 29 февраля |
| `RootRedirectTest` | 1 | Редирект `/` → `/en/docs/` |
| `MiddlewareOrderTest` | 1 | `LocaleMiddleware` после `SessionMiddleware` и до `CommonMiddleware` |
| `LocalizationAPITest` | 3 | `/ru/` и `/ky/`: переводы контента и `Content-Language` |
| `PostgreSQLIntegrationTest` | 3 | PostgreSQL: backend, case-insensitive email, Rating/MovieLanguage constraints (skip без `POSTGRES_DB`) |
| `RealConcurrencyTest` | 3 | Реальные гонки на PostgreSQL: рейтинг, избранное, регистрация (skip без `POSTGRES_DB`) |
| `LiveRedisTest` | 2 | Живой Redis: cache roundtrip и throttle-счётчик (skip без `REDIS_URL`) |

**Итого: 186 тестов ✅** (покрытие ~97% в полном прогоне PostgreSQL + Redis; на SQLite + LocMem — 178 passed, 8 skipped)

---

## 📁 Структура проекта

```
movie_7/
├── .github/workflows/ci.yml      # CI: ruff, mypy, SQLite + PostgreSQL/Redis coverage
├── .gitignore
├── LICENSE                       # MIT
├── pyproject.toml                # Конфигурация ruff и mypy
├── requirements.txt              # Runtime-зависимости (верхний уровень)
├── requirements.lock             # Runtime-lock с хэшами
├── requirements-dev.txt          # Dev-инструменты (верхний уровень)
├── requirements-dev.lock         # Lock с хэшами для разработки и CI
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
        ├── validators.py         # Валидаторы загрузок (изображения/видео)
        ├── tests.py              # 186 тестов
        ├── apps.py
        └── migrations/
            ├── 0001_initial.py
            ├── 0002_*_ky.py     # Миграция для кыргызского
            ├── 0003_*_more.py   # История (FK), уникальность оценок/избранного
            ├── 0004_*.py        # Уникальность непустого email (case-insensitive)
            ├── 0005_*.py        # Валидаторы загрузок (validators полей)
            ├── 0006_alter_movie_year.py # Movie.year — целочисленный год
            ├── 0007_birth_dates_for_director_and_actor.py # Дата рождения режиссёров/актёров
            ├── 0008_remove_profile_data_registered.py # Удаление дубля date_joined
            └── 0009_alter_moments_movie_moment_and_more.py # Языки, рейтинги, кадры, индекс истории
```

---

## 🛠️ Технологии

| Технология | Версия | Назначение |
|------------|--------|------------|
| Python | 3.12 | Язык программирования |
| Django | 5.2.20 | Web-фреймворк (LTS) |
| DRF | 3.18.3 | REST API |
| SimpleJWT | 5.5.1 | JWT-аутентификация |
| django-allauth | 65.23.1 | Соцсети (Google, GitHub): HTML-вход и сессия |
| django-cors-headers | 4.9.0 | CORS для запросов фронтенда |
| django-filter | 26.2 | Фильтрация API |
| django-phonenumber-field | 9.0.0 | Валидация телефонных номеров |
| python-dotenv | 1.2.4 | Загрузка настроек из `.env` |
| modeltranslation | 0.20.6 | Мультиязычность |
| drf-spectacular | 0.30.0 | Swagger-документация |
| Pillow | 13.0.0 | Загрузка и валидация изображений |
| psycopg | 3.3.10 | PostgreSQL (опционально) |
| WhiteNoise | 6.12.0 | Раздача статики |
| Gunicorn | 27.0.1 | WSGI-сервер |
| redis | 8.2.1 | Общий кэш для rate-limit (RedisCache) |
| Ruff | 0.17.8 | Линтер (dev) |
| Mypy + django-stubs | 2.5.0 / 6.1.4 | Статическая типизация (dev) |
| coverage | 7.18.0 | Покрытие тестами (dev) |
| GitHub Actions | — | CI: lint, typecheck, SQLite + PostgreSQL/Redis тесты (`.github/workflows/ci.yml`) |

---

<div align="center">

**Сделано с ❤️ для Movie Platform**

[Наверх ↑](#-movie-platform-api)

</div>
