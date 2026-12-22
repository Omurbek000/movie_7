from rest_framework.throttling import ScopedRateThrottle


class WriteScopedRateThrottle(ScopedRateThrottle):
    """ScopedRateThrottle только для write-методов (GET/HEAD/OPTIONS не считаются).

    Scope берётся из атрибута view.throttle_scope, как у обычного ScopedRateThrottle.
    """

    WRITE_METHODS = ('POST', 'PUT', 'PATCH', 'DELETE')

    def allow_request(self, request, view):
        if request.method not in self.WRITE_METHODS:
            return True
        return super().allow_request(request, view)
