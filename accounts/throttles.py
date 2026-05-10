"""
accounts.throttles
──────────────────
인증 API 전용 Rate Limit 클래스.

모든 클래스는 DRF SimpleRateThrottle 기반이며, 실제 rate 는
settings.REST_FRAMEWORK['DEFAULT_THROTTLE_RATES'] 에서 관리한다.

캐시 백엔드:
  - 개발: Django 기본 LocMemCache (프로세스 재시작 시 초기화)
  - 운영: settings.CACHES 를 Redis 로 교체 → 멀티 워커/서버 간 공유
"""

from rest_framework.throttling import SimpleRateThrottle


class LoginThrottle(SimpleRateThrottle):
    """
    무차별 대입(Brute-force) 방지 — IP 기반.
    로그인 요청 시 사용자가 아직 인증되지 않으므로 IP 로 식별한다.
    rate: settings DEFAULT_THROTTLE_RATES['login']
    """

    scope = 'login'

    def get_cache_key(self, request, view):
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request),
        }


class RefreshThrottle(SimpleRateThrottle):
    """
    토큰 갱신 과열 방지 — IP 기반.
    refresh 엔드포인트는 AllowAny 이므로 IP 로 식별한다.
    rate: settings DEFAULT_THROTTLE_RATES['token_refresh']
    """

    scope = 'token_refresh'

    def get_cache_key(self, request, view):
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request),
        }


class PasswordResetThrottle(SimpleRateThrottle):
    """
    비밀번호 재설정 메일 스팸 방지 — IP 기반.
    요청(request) 및 확인(confirm) 양쪽에 적용해 토큰 열거도 차단한다.
    rate: settings DEFAULT_THROTTLE_RATES['password_reset']
    """

    scope = 'password_reset'

    def get_cache_key(self, request, view):
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request),
        }


class EmailVerificationThrottle(SimpleRateThrottle):
    """
    이메일 인증 메일 스팸 방지 — 유저 기반(인증 시), IP 기반(미인증 fallback).
    인증된 유저는 user.pk 로 식별해 계정 단위로 제한한다.
    rate: settings DEFAULT_THROTTLE_RATES['email_verification']
    """

    scope = 'email_verification'

    def get_cache_key(self, request, view):
        if request.user and request.user.is_authenticated:
            ident = request.user.pk
        else:
            ident = self.get_ident(request)
        return self.cache_format % {
            'scope': self.scope,
            'ident': ident,
        }


class RegisterThrottle(SimpleRateThrottle):
    """
    회원가입 요청 남용 방지 — IP 기반.
    동일 IP에서 짧은 시간 내 대량 가입 시도(크레덴셜 스터핑 전단계)를 차단한다.
    rate: settings DEFAULT_THROTTLE_RATES['register']
    """

    scope = 'register'

    def get_cache_key(self, request, view):
        return self.cache_format % {
            'scope': self.scope,
            'ident': self.get_ident(request),
        }
