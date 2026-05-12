"""
backend.settings.base
──────────────────────
공통 기반 설정. dev.py / prod.py 에서 import 한다.
환경별로 달라지는 값(DEBUG, CORS, 이메일 등)은 각 파일에서 정의한다.
"""

from datetime import timedelta
from pathlib import Path

import environ

# ─── 경로 ────────────────────────────────────────────────────────────────────

# base.py 위치: backend/settings/base.py → 프로젝트 루트는 3단계 위
BASE_DIR = Path(__file__).resolve().parent.parent.parent

# ─── 환경변수 ─────────────────────────────────────────────────────────────────

env = environ.Env(
    DEBUG=(bool, False),
    USE_S3=(bool, False),
)

# .env 파일이 있을 때만 읽는다 (프로덕션에서는 실제 환경변수 사용)
_env_file = BASE_DIR / '.env'
if _env_file.exists():
    environ.Env.read_env(_env_file)

# ─── 필수 공통 설정 ───────────────────────────────────────────────────────────

SECRET_KEY = env('SECRET_KEY')
ALLOWED_HOSTS = env.list('ALLOWED_HOSTS', default=[])

# ─── 앱 ──────────────────────────────────────────────────────────────────────

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    # Third party
    'rest_framework',
    'rest_framework_simplejwt',
    'rest_framework_simplejwt.token_blacklist',
    'corsheaders',
    # Local apps
    'common',
    'accounts',
    'stores',
    'records',
]

# ─── 미들웨어 ─────────────────────────────────────────────────────────────────
#
# 순서 중요:
#   SecurityMiddleware     — HSTS, nosniff, referrer 등 Django 기본 보안 헤더
#   SecurityHeadersMiddleware — CSP, Permissions-Policy
#   CorsMiddleware         — CORS 처리 (가장 먼저 Origin 헤더를 처리해야 함)

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'backend.middleware.SecurityHeadersMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'corsheaders.middleware.CorsMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

# ─── 보안 헤더 (SecurityMiddleware 위임) ─────────────────────────────────────
#
# 운영 환경에서 prod.py 가 SECURE_SSL_REDIRECT / SECURE_HSTS_* 를 추가로 설정한다.

SECURE_CONTENT_TYPE_NOSNIFF = True                     # X-Content-Type-Options: nosniff
SECURE_REFERRER_POLICY = 'strict-origin-when-cross-origin'  # Referrer-Policy
SECURE_CROSS_ORIGIN_OPENER_POLICY = 'same-origin'      # COOP

# ─── URL ─────────────────────────────────────────────────────────────────────

ROOT_URLCONF = 'backend.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'backend.wsgi.application'

# ─── 데이터베이스 ─────────────────────────────────────────────────────────────

DATABASES = {
    'default': env.db('DATABASE_URL', default=f'sqlite:///{BASE_DIR / "db.sqlite3"}')
}

# ─── 비밀번호 검증 ────────────────────────────────────────────────────────────

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

# ─── 국제화 ──────────────────────────────────────────────────────────────────

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'Asia/Seoul'
USE_I18N = True
USE_TZ = True

# ─── 정적 / 미디어 ────────────────────────────────────────────────────────────

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'   # collectstatic 출력 경로

MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

# ─── Storage backend (USE_S3 토글) ───────────────────────────────────────────

USE_S3 = env.bool('USE_S3', default=False)

if USE_S3:
    AWS_ACCESS_KEY_ID = env('AWS_ACCESS_KEY_ID')
    AWS_SECRET_ACCESS_KEY = env('AWS_SECRET_ACCESS_KEY')
    AWS_STORAGE_BUCKET_NAME = env('AWS_STORAGE_BUCKET_NAME')
    AWS_S3_REGION_NAME = env('AWS_S3_REGION_NAME', default='ap-northeast-2')
    AWS_S3_FILE_OVERWRITE = False
    AWS_DEFAULT_ACL = None
    AWS_QUERYSTRING_AUTH = env.bool('AWS_QUERYSTRING_AUTH', default=False)
    AWS_S3_CUSTOM_DOMAIN = env('AWS_S3_CUSTOM_DOMAIN', default='')

    STORAGES = {
        'default': {'BACKEND': 'storages.backends.s3.S3Storage'},
        'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'},
    }

# ─── 기타 ────────────────────────────────────────────────────────────────────

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
AUTH_USER_MODEL = 'accounts.User'

# ─── CORS ────────────────────────────────────────────────────────────────────

CORS_ALLOW_CREDENTIALS = True
# CORS_ALLOWED_ORIGINS / CORS_ALLOWED_ORIGIN_REGEXES : dev.py / prod.py 에서 정의

# 방문자 QR/공유 링크의 기준 URL. 환경별 프론트 도메인으로 설정한다.
PUBLIC_BASE_URL = env('PUBLIC_BASE_URL', default='https://bokbuk.app')
# 동적 QR 리다이렉트 URL의 기준 URL. 비워두면 요청 호스트를 사용한다.
QR_REDIRECT_BASE_URL = env('QR_REDIRECT_BASE_URL', default='')

# ─── DRF ─────────────────────────────────────────────────────────────────────

REST_FRAMEWORK = {
    'DEFAULT_AUTHENTICATION_CLASSES': [
        'rest_framework_simplejwt.authentication.JWTAuthentication',
    ],
    'DEFAULT_PERMISSION_CLASSES': [
        'rest_framework.permissions.IsAuthenticated',
    ],
    'DEFAULT_PAGINATION_CLASS': 'rest_framework.pagination.PageNumberPagination',
    'PAGE_SIZE': 20,
    'DEFAULT_THROTTLE_RATES': {
        'memory_create': '30/minute',
        'memory_report': '30/minute',
        'public_upload': '30/minute',
        'login': '5/minute',
        'token_refresh': '30/minute',
        'password_reset': '3/hour',
        'email_verification': '3/hour',
        'register': '5/hour',
    },
}

# ─── JWT ─────────────────────────────────────────────────────────────────────

SIMPLE_JWT = {
    'ACCESS_TOKEN_LIFETIME': timedelta(hours=1),
    'REFRESH_TOKEN_LIFETIME': timedelta(days=7),
    'ROTATE_REFRESH_TOKENS': True,
    'BLACKLIST_AFTER_ROTATION': True,
    'AUTH_HEADER_TYPES': ('Bearer',),
    'USER_ID_FIELD': 'id',
    'USER_ID_CLAIM': 'user_id',
}

# ─── 인증 쿠키 ───────────────────────────────────────────────────────────────

OWNER_REFRESH_COOKIE = 'owner_refresh'
OWNER_REFRESH_COOKIE_PATH = '/api/v1/owner/auth'
OWNER_REFRESH_COOKIE_SAMESITE = 'Lax'

# ─── 이메일 ──────────────────────────────────────────────────────────────────

DEFAULT_FROM_EMAIL = env('DEFAULT_FROM_EMAIL', default='noreply@bokbuk.app')
# EMAIL_BACKEND : dev.py → console, prod.py → smtp
