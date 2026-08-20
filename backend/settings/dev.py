"""
backend.settings.dev
─────────────────────
개발 환경 설정.

기본 활성화: DJANGO_ENV 미설정 또는 production 이 아닌 값.
직접 지정: DJANGO_SETTINGS_MODULE=backend.settings.dev
"""

from .base import *  # noqa: F401, F403

# ─── 개발 전용 설정 ───────────────────────────────────────────────────────────

DEBUG = True

# 개발 중에는 모든 호스트 허용 (프로덕션에서는 반드시 제한)
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['*'])

# ─── CORS ─────────────────────────────────────────────────────────────────────

CORS_ALLOWED_ORIGINS = env.list(
    'CORS_ALLOWED_ORIGINS',
    default=[
        'http://localhost:3000',
        'http://localhost:8080',
        'http://127.0.0.1:3000',
    ],
)

# ngrok 터널 (개발/데모 전용 — 프로덕션에서는 제거)
CORS_ALLOWED_ORIGIN_REGEXES = env.list(
    'CORS_ALLOWED_ORIGIN_REGEXES',
    default=[
        r'^https://[\w-]+\.ngrok-free\.dev$',
        r'^https://[\w-]+\.ngrok\.app$',
    ],
)

# ─── 이메일 (터미널 출력) ─────────────────────────────────────────────────────

EMAIL_BACKEND = 'django.core.mail.backends.console.EmailBackend'

# ─── 보안 헤더 완화 (HTTP 개발 서버 호환) ────────────────────────────────────

# 개발 시 HTTP를 사용하므로 HTTPS 전용 쿠키 비활성화
SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
# SSL 리디렉션 없음
SECURE_SSL_REDIRECT = False

# ─── ngrok 프록시 뒤에서 https 인식 ──────────────────────────────────────────
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')
CSRF_TRUSTED_ORIGINS = ['https://*.ngrok-free.dev', 'https://*.ngrok.app']