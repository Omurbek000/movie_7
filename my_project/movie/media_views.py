"""Защищённая раздача media: Pro-видео и кадры только по signed URL."""
import mimetypes
import posixpath
from pathlib import Path
from urllib.parse import quote

from django.conf import settings
from django.core import signing
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, Http404, HttpResponse
from django.urls import re_path
from django.views.decorators.http import require_safe

from .models import Moments, MovieLanguage
from .permissions import has_pro_access

PROTECTED_MEDIA_DIRS = ('movie_videos/', 'movie_moment/')


def _normalize_path(path):
    path = (path or '').replace('\\', '/')
    if '\x00' in path:
        raise Http404
    normalized = posixpath.normpath(path)
    if (normalized in ('', '.', '..')
            or normalized.startswith('/')
            or normalized.startswith('../')
            or '/../' in normalized):
        raise Http404
    return normalized


def _media_kind(path):
    """public — можно всем; pro — только Pro/staff или signed URL; unknown — 404."""
    if not path.lower().startswith(PROTECTED_MEDIA_DIRS):
        return 'public'

    statuses = set(
        MovieLanguage.objects.filter(video__iexact=path)
        .values_list('movie__status_movie', flat=True)
    )
    statuses.update(
        Moments.objects.filter(movie_moment__iexact=path)
        .values_list('movie__status_movie', flat=True)
    )
    if 'pro' in statuses:
        return 'pro'
    if statuses:
        return 'public'
    return 'unknown'


def _has_signed_access(request, path):
    if has_pro_access(request.user):
        return True
    token = request.GET.get('token')
    if not token:
        return False
    try:
        signed_path = signing.loads(
            token,
            salt=getattr(settings, 'PROTECTED_MEDIA_SALT', 'protected-media'),
            max_age=getattr(settings, 'PROTECTED_MEDIA_URL_TTL', 3600),
        )
    except (signing.BadSignature, ValueError, TypeError):
        return False
    return signed_path == path


def protected_media_url(path, request=None):
    """Строит signed URL для Pro-файла; request делает URL абсолютным."""
    path = (path or '').replace('\\', '/').lstrip('/')
    token = signing.dumps(
        path, salt=getattr(settings, 'PROTECTED_MEDIA_SALT', 'protected-media')
    )
    url = f'{settings.MEDIA_URL}{quote(path, safe="/")}?token={quote(token, safe="")}'
    if request is not None:
        return request.build_absolute_uri(url)
    return url


@require_safe
def protected_media(request, path):
    normalized = _normalize_path(path)
    kind = _media_kind(normalized)

    if kind == 'unknown':
        raise Http404
    if kind == 'pro' and not _has_signed_access(request, normalized):
        raise PermissionDenied

    root = Path(settings.MEDIA_ROOT).resolve()
    try:
        target = (root / normalized).resolve()
        target.relative_to(root)
    except (OSError, RuntimeError, ValueError):
        raise Http404 from None
    if not target.is_file():
        raise Http404

    content_type = mimetypes.guess_type(str(target))[0] or 'application/octet-stream'
    cache_control = 'private, no-store' if kind == 'pro' else 'public, max-age=3600'

    if getattr(settings, 'USE_X_ACCEL_REDIRECT', False):
        prefix = getattr(
            settings, 'PROTECTED_MEDIA_ACCEL_PREFIX', '/__protected_media__/'
        ).rstrip('/') + '/'
        accel_response = HttpResponse(content_type=content_type)
        accel_response['X-Accel-Redirect'] = f'{prefix}{quote(normalized, safe="/")}'
        accel_response['Cache-Control'] = cache_control
        return accel_response

    try:
        file_handle = open(target, 'rb')
    except OSError:
        raise Http404 from None
    file_response = FileResponse(file_handle, content_type=content_type)
    file_response['Cache-Control'] = cache_control
    return file_response


media_urlpatterns = [
    re_path(r'^media/(?P<path>.*)$', protected_media, name='protected-media'),
]
