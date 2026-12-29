"""
Django settings for my_project project.

Настройки читаются из переменных окружения / файла .env (пример: .env.example).
"""
import os
from datetime import timedelta
from pathlib import Path

from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

# Build paths inside the project like this: BASE_DIR / 'subdir'.
BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / '.env')


def env_bool(name, default=False):
    """Читает boolean из env: 'true'/'1'/'yes' -> True."""
    return os.getenv(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


def env_list(name, default=''):
    """Читает список из env через запятую."""
    return [item.strip() for item in os.getenv(name, default).split(',') if item.strip()]


# SECURITY WARNING: keep the secret key used in production secret!
SECRET_KEY = os.getenv('SECRET_KEY')
if not SECRET_KEY:
    raise ImproperlyConfigured(
        'SECRET_KEY не задан. Создайте файл .env (пример: .env.example) '
        'и укажите SECRET_KEY.'
    )

# В production обязательно DEBUG=False (безопасный дефолт).
DEBUG = env_bool('DEBUG', False)

ALLOWED_HOSTS = env_list('ALLOWED_HOSTS', 'localhost,127.0.0.1')
if DEBUG:
    ALLOWED_HOSTS += ['testserver']

# CORS: фронт на отдельном origin (Vite/React).
# Dev-origin'ы используются только при DEBUG=True; в production задайте env явно.
DEFAULT_DEV_CORS_ORIGINS = (
    'http://localhost:5173,http://127.0.0.1:5173,'
    'http://localhost:3000,http://localhost:8080'
)
CORS_ALLOWED_ORIGINS = env_list(
    'CORS_ALLOWED_ORIGINS',
    DEFAULT_DEV_CORS_ORIGINS if DEBUG else '',
)
CORS_ALLOW_CREDENTIALS = env_bool('CORS_ALLOW_CREDENTIALS', False)
CSRF_TRUSTED_ORIGINS = env_list('CSRF_TRUSTED_ORIGINS', '')


# Application definition

INSTALLED_APPS = [
    'modeltranslation',
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'rest_framework',
    'drf_spectacular',
    'movie',
    'phonenumber_field',
    'django_filters',
    'corsheaders',
    'allauth',
    'allauth.account',
    'allauth.socialaccount',
    'allauth.socialaccount.providers.google',
    'allauth.socialaccount.providers.github',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'whitenoise.middleware.WhiteNoiseMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.locale.LocaleMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
    'allauth.account.middleware.AccountMiddleware',
]

ROOT_URLCONF = 'my_project.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'my_project.wsgi.application'


# Database
# По умолчанию SQLite для разработки. Для production задайте POSTGRES_DB и др.
if os.getenv('POSTGRES_DB'):
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.postgresql',
            'NAME': os.getenv('POSTGRES_DB'),
            'USER': os.getenv('POSTGRES_USER', 'postgres'),
            'PASSWORD': os.getenv('POSTGRES_PASSWORD', ''),
            'HOST': os.getenv('POSTGRES_HOST', 'localhost'),
            'PORT': os.getenv('POSTGRES_PORT', '5432'),
            'CONN_MAX_AGE': int(os.getenv('DB_CONN_MAX_AGE', '60')),
        }
    }
else:
    DATABASES = {
        'default': {
            'ENGINE': 'django.db.backends.sqlite3',
            'NAME': str(BASE_DIR / 'db.sqlite3'),
        }
    }


# Cache: Redis обязателен в production, чтобы rate-limit был общим для воркеров.
REDIS_URL = os.getenv('REDIS_URL', '').strip()
if REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': REDIS_URL,
        }
    }
elif DEBUG:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'movie-local-cache',
        }
    }
else:
    raise ImproperlyConfigured(
        'REDIS_URL не задан. При DEBUG=False требуется Redis '
        '(например, REDIS_URL=redis://127.0.0.1:6379/1), иначе rate-limit '
        'не будет общим между воркерами.'
    )


# Password validation

AUTH_PASSWORD_VALIDATORS = [
    {
        'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator',
    },
    {
        'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator',
    },
]


# Internationalization

LANGUAGE_CODE = 'en'

TIME_ZONE = 'Asia/Bishkek'

USE_I18N = True

USE_TZ = True

LANGUAGES = (
    ('en', 'English'),
    ('ru', 'Russian'),
    ('ky', 'Kyrgyz'),
)

MODELTRANSLATION_DEFAULT_LANGUAGE = 'en'

MODELTRANSLATION_LANGUAGES = ('en', 'ru', 'ky')


# Static files (CSS, JavaScript, Images)

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'

STORAGES = {
    'default': {
        'BACKEND': 'django.core.files.storage.FileSystemStorage',
    },
    'staticfiles': {
        'BACKEND': 'whitenoise.storage.CompressedManifestStaticFilesStorage',
    },
}

MEDIA_ROOT = os.path.join(BASE_DIR, 'media')
MEDIA_URL = '/media/'

# Защищённые media: Pro-видео/кадры отдаются только по signed URL.
USE_X_ACCEL_REDIRECT = env_bool('USE_X_ACCEL_REDIRECT', False)
PROTECTED_MEDIA_ACCEL_PREFIX = os.getenv(
    'PROTECTED_MEDIA_ACCEL_PREFIX', '/__protected_media__/'
)
PROTECTED_MEDIA_URL_TTL = int(os.getenv('PROTECTED_MEDIA_URL_TTL', '3600'))
PROTECTED_MEDIA_SALT = 'protected-media'

# Default primary key field type

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

AUTH_USER_MODEL = 'movie.Profile'


REST_FRAMEWORK = {
    'DEFAULT_FILTER_BACKENDS': ['django_filters.rest_framework.DjangoFilterBackend'],
    'DEFAULT_AUTHENTICATION_CLASSES': (
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ),
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 10,
    'DEFAULT_SCHEMA_CLASS': 'drf_spectacular.openapi.AutoSchema',
    'DEFAULT_THROTTLE_RATES': {
        'auth': os.getenv('AUTH_THROTTLE_RATE', '20/min'),
        'password': os.getenv('PASSWORD_THROTTLE_RATE', '20/min'),
        'rating': os.getenv('RATING_THROTTLE_RATE', '30/min'),
        'history': os.getenv('HISTORY_THROTTLE_RATE', '60/min'),
        'favorite': os.getenv('FAVORITE_THROTTLE_RATE', '30/min'),
        'upload': os.getenv('UPLOAD_THROTTLE_RATE', '10/min'),
    },
}

SPECTACULAR_SETTINGS = {
    'TITLE': 'Movie Site API',
    'DESCRIPTION': 'API для сайта фильмов с рейтингами, избранным и историей просмотров',
    'VERSION': 'v1',
    'SERVE_INCLUDE_SCHEMA': False,
    'ENUM_NAME_OVERRIDES': {
        'StatusEnum': 'movie.models.STATUS_CHOICES',
    },
}

AUTHENTICATION_BACKENDS = [
    'django.contrib.auth.backends.ModelBackend',
    'allauth.account.auth_backends.AuthenticationBackend',
]

# Email: console в разработке; в production обязательны реальный backend и параметры.
# Иначе письма (включая reset-ссылки) уходят в лог/никуда — fail-fast на старте.
SMTP_EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
DEV_EMAIL_BACKENDS = {
    'django.core.mail.backends.console.EmailBackend',
    'django.core.mail.backends.locmem.EmailBackend',
    'django.core.mail.backends.filebased.EmailBackend',
    'django.core.mail.backends.dummy.EmailBackend',
}
EMAIL_BACKEND_ENV = os.getenv('EMAIL_BACKEND', '').strip()
if DEBUG:
    EMAIL_BACKEND = EMAIL_BACKEND_ENV or 'django.core.mail.backends.console.EmailBackend'
else:
    if not EMAIL_BACKEND_ENV:
        raise ImproperlyConfigured(
            'EMAIL_BACKEND не задан. При DEBUG=False требуется реальный backend '
            f'отправки писем (например, EMAIL_BACKEND={SMTP_EMAIL_BACKEND}), '
            'иначе письма сброса пароля не будут доставлены.'
        )
    if EMAIL_BACKEND_ENV in DEV_EMAIL_BACKENDS:
        raise ImproperlyConfigured(
            f'EMAIL_BACKEND={EMAIL_BACKEND_ENV} недопустим при DEBUG=False: '
            f'письма не будут доставлены. Укажите {SMTP_EMAIL_BACKEND} '
            'или другой реальный backend.'
        )
    EMAIL_BACKEND = EMAIL_BACKEND_ENV

RAW_EMAIL_HOST = os.getenv('EMAIL_HOST', '').strip()
RAW_DEFAULT_FROM_EMAIL = os.getenv('DEFAULT_FROM_EMAIL', '').strip()
if not DEBUG:
    if EMAIL_BACKEND == SMTP_EMAIL_BACKEND and not RAW_EMAIL_HOST:
        raise ImproperlyConfigured(
            'EMAIL_HOST не задан. При DEBUG=False с SMTP backend требуется '
            'адрес SMTP-сервера (например, EMAIL_HOST=smtp.example.com).'
        )
    if not RAW_DEFAULT_FROM_EMAIL:
        raise ImproperlyConfigured(
            'DEFAULT_FROM_EMAIL не задан. При DEBUG=False требуется реальный '
            'адрес отправителя (например, DEFAULT_FROM_EMAIL=noreply@example.com).'
        )

EMAIL_HOST = RAW_EMAIL_HOST or 'localhost'
EMAIL_PORT = int(os.getenv('EMAIL_PORT', '25'))
EMAIL_HOST_USER = os.getenv('EMAIL_HOST_USER', '')
EMAIL_HOST_PASSWORD = os.getenv('EMAIL_HOST_PASSWORD', '')
EMAIL_USE_TLS = env_bool('EMAIL_USE_TLS', False)
DEFAULT_FROM_EMAIL = RAW_DEFAULT_FROM_EMAIL or 'noreply@movie.local'

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=5),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "ROTATE_REFRESH_TOKENS": False,
    "BLACKLIST_AFTER_ROTATION": False,
    "AUTH_HEADER_TYPES": ("Bearer",),
}

# Безопасность: в production (DEBUG=False) включается автоматически,
# каждое значение можно переопределить через env.
SECURE_SSL_REDIRECT = env_bool('SECURE_SSL_REDIRECT', not DEBUG)
SESSION_COOKIE_SECURE = env_bool('SESSION_COOKIE_SECURE', not DEBUG)
CSRF_COOKIE_SECURE = env_bool('CSRF_COOKIE_SECURE', not DEBUG)
SECURE_HSTS_SECONDS = int(
    os.getenv('SECURE_HSTS_SECONDS', '0' if DEBUG else '31536000')
)
SECURE_HSTS_INCLUDE_SUBDOMAINS = env_bool(
    'SECURE_HSTS_INCLUDE_SUBDOMAINS', not DEBUG
)
SECURE_HSTS_PRELOAD = env_bool('SECURE_HSTS_PRELOAD', not DEBUG)
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = 'DENY'

# Доверять X-Forwarded-Proto можно только за прокси, который перезаписывает заголовок.
if env_bool('USE_X_FORWARDED_PROTO', False):
    SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# Ограничение размера тела запроса (защита от простого DoS).
DATA_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv('DATA_UPLOAD_MAX_MEMORY_SIZE', str(10 * 1024 * 1024))
)

# Лимиты загрузок: файлы больше FILE_UPLOAD_MAX_MEMORY_SIZE буферизуются на диск,
# жёсткие ограничения размера/формата/разрешения задают валидаторы в movie/validators.py.
FILE_UPLOAD_MAX_MEMORY_SIZE = int(
    os.getenv('FILE_UPLOAD_MAX_MEMORY_SIZE', str(2621440))
)
MAX_IMAGE_UPLOAD_SIZE = int(
    os.getenv('MAX_IMAGE_UPLOAD_SIZE', str(5 * 1024 * 1024))
)
MAX_IMAGE_WIDTH = int(os.getenv('MAX_IMAGE_WIDTH', '4096'))
MAX_IMAGE_HEIGHT = int(os.getenv('MAX_IMAGE_HEIGHT', '4096'))
MAX_VIDEO_UPLOAD_SIZE = int(
    os.getenv('MAX_VIDEO_UPLOAD_SIZE', str(200 * 1024 * 1024))
)
