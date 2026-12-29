import os

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone
from PIL import Image, UnidentifiedImageError

ALLOWED_IMAGE_FORMATS = ('JPEG', 'PNG', 'WEBP')
IMAGE_FORMAT_EXTENSIONS = {
    'JPEG': {'.jpg', '.jpeg'},
    'PNG': {'.png'},
    'WEBP': {'.webp'},
}
ALLOWED_VIDEO_EXTENSIONS = ['mp4', 'webm', 'mov']


def _format_limit(limit_bytes):
    limit_mb = limit_bytes / (1024 * 1024)
    if limit_mb >= 1:
        return f'{limit_mb:g} МБ'
    return f'{limit_bytes} байт'


def validate_image_upload(file):
    """Проверяет размер, реальный формат и разрешение загружаемого изображения."""
    size = getattr(file, 'size', None)
    if size is not None and size > settings.MAX_IMAGE_UPLOAD_SIZE:
        raise ValidationError(
            f'Размер изображения не должен превышать '
            f'{_format_limit(settings.MAX_IMAGE_UPLOAD_SIZE)}.'
        )

    try:
        file.seek(0)
        with Image.open(file) as image:
            image_format = image.format
            width, height = image.size
            image.verify()
    except (UnidentifiedImageError, OSError, ValueError,
            Image.DecompressionBombError):
        raise ValidationError('Файл не является корректным изображением.') from None
    finally:
        file.seek(0)

    if image_format not in ALLOWED_IMAGE_FORMATS:
        raise ValidationError(
            'Недопустимый формат изображения. Разрешены JPEG, PNG и WebP.'
        )
    extension = os.path.splitext(getattr(file, 'name', ''))[1].lower()
    if extension not in IMAGE_FORMAT_EXTENSIONS[image_format]:
        raise ValidationError(
            'Расширение файла не соответствует формату изображения. '
            'Допустимы .jpg/.jpeg, .png и .webp.'
        )
    if width > settings.MAX_IMAGE_WIDTH or height > settings.MAX_IMAGE_HEIGHT:
        raise ValidationError(
            f'Разрешение изображения не должно превышать '
            f'{settings.MAX_IMAGE_WIDTH}×{settings.MAX_IMAGE_HEIGHT} пикселей.'
        )
    return file


def validate_video_upload(file):
    """Проверяет размер видеофайла (формат проверяется FileExtensionValidator)."""
    size = getattr(file, 'size', None)
    if size is not None and size > settings.MAX_VIDEO_UPLOAD_SIZE:
        raise ValidationError(
            f'Размер видео не должен превышать '
            f'{_format_limit(settings.MAX_VIDEO_UPLOAD_SIZE)}.'
        )
    return file


def validate_birth_date(value):
    """Проверяет, что дата рождения не находится в будущем."""
    if value > timezone.localdate():
        raise ValidationError('Дата рождения не может быть в будущем.')
    return value
