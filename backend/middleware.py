"""
backend.middleware
──────────────────
커스텀 미들웨어 모음.
"""

from django.conf import settings


# ─── 보안 헤더 기본값 ─────────────────────────────────────────────────────────
#
# Django SecurityMiddleware가 처리하지 않는 헤더:
#   - Content-Security-Policy (CSP)
#   - Permissions-Policy
#
# 나머지 보안 헤더는 settings.py의 SECURE_* 옵션으로 SecurityMiddleware가 처리:
#   - X-Content-Type-Options   : SECURE_CONTENT_TYPE_NOSNIFF = True
#   - Referrer-Policy          : SECURE_REFERRER_POLICY
#   - Cross-Origin-Opener-Policy: SECURE_CROSS_ORIGIN_OPENER_POLICY
#   - Strict-Transport-Security: SECURE_HSTS_SECONDS, SECURE_HSTS_INCLUDE_SUBDOMAINS
#
# CSP 참고:
#   script-src 'unsafe-inline' — Django 어드민의 인라인 스크립트 호환.
#   어드민을 비활성화하거나 CSP 강화가 필요한 경우
#   settings.SECURITY_HEADERS 로 오버라이드한다.

_DEFAULTS: dict[str, str] = {
    'Content-Security-Policy': (
        "default-src 'none'; "
        "script-src 'self' 'unsafe-inline'; "
        "style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' data:; "
        "connect-src 'self'; "
        "frame-ancestors 'none'; "
        "base-uri 'self'; "
        "form-action 'self';"
    ),
    'Permissions-Policy': (
        'camera=(), microphone=(), geolocation=(), payment=()'
    ),
}


class SecurityHeadersMiddleware:
    """
    CSP + Permissions-Policy 를 모든 응답에 추가한다.

    settings.SECURITY_HEADERS (dict) 로 헤더를 추가하거나 기본값을 오버라이드한다.

    예시 (settings/prod.py):
        SECURITY_HEADERS = {
            'Content-Security-Policy': "default-src 'self'; ...",
        }
    """

    def __init__(self, get_response):
        self.get_response = get_response
        overrides: dict[str, str] = getattr(settings, 'SECURITY_HEADERS', {})
        self._headers = {**_DEFAULTS, **overrides}

    def __call__(self, request):
        response = self.get_response(request)
        for header, value in self._headers.items():
            response[header] = value
        return response
