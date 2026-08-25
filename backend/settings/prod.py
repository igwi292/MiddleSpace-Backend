"""
backend.settings.prod
──────────────────────
운영 환경 보안 설정.

활성화: DJANGO_ENV=production
직접 지정: DJANGO_SETTINGS_MODULE=backend.settings.prod

필수 환경변수 (미설정 시 ImproperlyConfigured 예외 발생):
  SECRET_KEY
  EMAIL_HOST, EMAIL_HOST_USER, EMAIL_HOST_PASSWORD

권장 환경변수 (기본값 있음):
  ALLOWED_HOSTS (기본: .azurewebsites.net)
  CSRF_TRUSTED_ORIGINS (기본: https://*.azurewebsites.net)
  CORS_ALLOWED_ORIGINS (기본: 빈 리스트 — 프론트 도메인 지정 필요)
  DB_PATH (기본: /home/data/db.sqlite3)
  MEDIA_ROOT (기본: /home/data/media)
  REDIS_URL (미설정 시 LocMemCache 사용 — 워커 간 throttle 미공유)
  EMAIL_HOST_PORT (기본: 587)
"""

import os

from .base import *  # noqa: F401, F403

# ─── 기본 ─────────────────────────────────────────────────────────────────────

DEBUG = False

# Azure App Service 기본 도메인을 fallback 으로 허용해 배포 직후 접근 불가를 방지한다.
# 커스텀 도메인은 ALLOWED_HOSTS 환경변수로 덮어쓴다.
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=['.azurewebsites.net'])

# ─── CORS / CSRF ──────────────────────────────────────────────────────────────

# 운영에서 ngrok 와일드카드를 절대 허용하지 않는다
CORS_ALLOWED_ORIGINS = env.list('CORS_ALLOWED_ORIGINS', default=[])
CORS_ALLOWED_ORIGIN_REGEXES = []  # 운영 환경에서 regex 화이트리스트 비활성화

# CSRF 검증 대상 도메인 (POST 요청 출처). Azure 기본 도메인은 항상 신뢰한다.
CSRF_TRUSTED_ORIGINS = env.list(
    'CSRF_TRUSTED_ORIGINS',
    default=['https://*.azurewebsites.net'],
)

# ─── WhiteNoise (정적 파일 서빙) ─────────────────────────────────────────────
#
# SecurityMiddleware 바로 다음에 배치해야 collectstatic 결과물을 gunicorn 이
# 직접 서빙할 수 있다.

_security_idx = MIDDLEWARE.index('django.middleware.security.SecurityMiddleware')
MIDDLEWARE = (
    MIDDLEWARE[: _security_idx + 1]
    + ['whitenoise.middleware.WhiteNoiseMiddleware']
    + MIDDLEWARE[_security_idx + 1 :]
)

# ─── 영구 저장소 (Azure App Service: /home 만 재시작 후 유지) ────────────────

_PERSIST_ROOT = '/home/data'
DB_PATH = env('DB_PATH', default=f'{_PERSIST_ROOT}/db.sqlite3')
MEDIA_ROOT = env('MEDIA_ROOT', default=f'{_PERSIST_ROOT}/media')

os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
os.makedirs(MEDIA_ROOT, exist_ok=True)

# base.py 의 DATABASE_URL 기본값 대신 DB_PATH 를 사용한다.
# DATABASE_URL 을 명시하면 그 값이 우선한다.
DATABASES = {
    'default': env.db('DATABASE_URL', default=f'sqlite:///{DB_PATH}'),
}

# ─── HTTPS / SSL ──────────────────────────────────────────────────────────────

# HTTP → HTTPS 강제 리디렉션 (nginx/LB가 처리하면 False 로 설정 가능)
SECURE_SSL_REDIRECT = env.bool('SECURE_SSL_REDIRECT', default=True)

# nginx/LB가 HTTPS를 종료하는 경우 X-Forwarded-Proto 헤더로 HTTPS 여부를 판단한다.
# SECURE_SSL_REDIRECT=False 로 설정해도 이 헤더 없이는 리디렉션 루프가 발생할 수 있다.
SECURE_PROXY_SSL_HEADER = ('HTTP_X_FORWARDED_PROTO', 'https')

# HSTS: 2년 (preload list 등록 요건 충족)
SECURE_HSTS_SECONDS = 63072000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True

# ─── 쿠키 보안 ───────────────────────────────────────────────────────────────

SESSION_COOKIE_SECURE = True      # HTTPS 전용 세션 쿠키
SESSION_COOKIE_HTTPONLY = True    # JS 접근 차단
SESSION_COOKIE_SAMESITE = 'Lax'  # CSRF 방어 (기본값)

CSRF_COOKIE_SECURE = True         # HTTPS 전용 CSRF 쿠키
CSRF_COOKIE_HTTPONLY = True       # JS 접근 차단
CSRF_COOKIE_SAMESITE = 'Lax'

# ─── 추가 보안 헤더 (SecurityMiddleware) ─────────────────────────────────────
# SECURE_CONTENT_TYPE_NOSNIFF, SECURE_REFERRER_POLICY, SECURE_CROSS_ORIGIN_OPENER_POLICY
# 는 base.py 에서 이미 활성화되어 있음.

# ─── CSP 강화 (SecurityHeadersMiddleware 오버라이드) ─────────────────────────
#
# 운영 환경에서 CSP를 더 엄격하게 적용할 경우 아래 주석을 해제한다.
# 단, Django 어드민을 비활성화하거나 nonce 기반 CSP로 전환 후 적용할 것.
#
# SECURITY_HEADERS = {
#     'Content-Security-Policy': (
#         "default-src 'none'; "
#         "script-src 'self'; "          # 'unsafe-inline' 제거
#         "style-src 'self'; "           # 'unsafe-inline' 제거
#         "img-src 'self' data: blob:; "
#         "font-src 'self' data:; "
#         "connect-src 'self'; "
#         "frame-ancestors 'none'; "
#         "base-uri 'self'; "
#         "form-action 'self';"
#     ),
# }

# ─── 캐시 (DRF throttle 백엔드) ──────────────────────────────────────────────
#
# REDIS_URL 이 명시적으로 설정된 경우에만 Redis 캐시를 사용한다.
# 미설정 시에는 LocMemCache 로 fallback — 프로세스 단위 저장이라 워커/인스턴스
# 간 throttle 상태가 공유되지 않지만, Redis 미가용 환경에서 500 을 방지한다.
# Azure Cache for Redis 를 붙이면 REDIS_URL 을 지정해 자동 전환된다.

_REDIS_URL = env('REDIS_URL', default='')
if _REDIS_URL:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.redis.RedisCache',
            'LOCATION': _REDIS_URL,
        }
    }
else:
    CACHES = {
        'default': {
            'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
            'LOCATION': 'bokbuk-prod',
        }
    }

# ─── 이메일 (SMTP) ────────────────────────────────────────────────────────────

EMAIL_BACKEND = 'django.core.mail.backends.smtp.EmailBackend'
EMAIL_HOST = env('EMAIL_HOST')
EMAIL_PORT = env.int('EMAIL_HOST_PORT', default=587)
EMAIL_USE_TLS = env.bool('EMAIL_USE_TLS', default=True)
EMAIL_HOST_USER = env('EMAIL_HOST_USER')
EMAIL_HOST_PASSWORD = env('EMAIL_HOST_PASSWORD')

# ─── 로깅 ────────────────────────────────────────────────────────────────────
#
# 컨테이너 환경에 적합한 stdout 스트림 핸들러.
# 파일 로깅이 필요하면 'filename' 핸들러를 추가한다.

LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'json': {
            '()': 'django.utils.log.ServerFormatter',
            'format': '[%(asctime)s] %(levelname)s %(name)s %(message)s',
        },
    },
    'handlers': {
        'console': {
            'class': 'logging.StreamHandler',
            'formatter': 'json',
        },
    },
    'root': {
        'handlers': ['console'],
        'level': env('LOG_LEVEL', default='WARNING'),
    },
    'loggers': {
        'django.security': {
            'handlers': ['console'],
            'level': 'INFO',
            'propagate': False,
        },
        'django.request': {
            'handlers': ['console'],
            'level': 'ERROR',
            'propagate': False,
        },
    },
}
