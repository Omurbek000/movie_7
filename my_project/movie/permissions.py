from rest_framework import permissions


def has_pro_access(user):
    """Доступ к Pro-контенту: Pro-пользователи и staff. Simple и анонимы — нет."""
    return bool(
        user
        and user.is_authenticated
        and (user.status == 'pro' or user.is_staff)
    )


class CheckStatus(permissions.BasePermission):
    """Pro-пользователи и staff видят весь контент. Simple — только бесплатный."""

    def has_permission(self, request, view):
        return True

    def has_object_permission(self, request, view, obj):
        if has_pro_access(request.user):
            return True
        if obj.status_movie == 'simple':
            return True
        return False


class IsOwnerOrReadOnly(permissions.BasePermission):
    """Пользователь может редактировать только свои объекты"""

    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.user == request.user


class IsAdminOrReadOnly(permissions.BasePermission):
    """Читать каталог могут все, изменять — только staff-пользователи."""

    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return True
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_staff
        )