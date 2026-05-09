"""
accounts.views
──────────────
인증 / 프로필 / 대시보드 뷰.
"""

import base64
import json

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, permissions, status as http_status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.models import AuthSession, OwnerProfile, User
from accounts.permissions import IsOwner
from accounts.serializers import (
    OwnerLoginSerializer,
    OwnerProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from records.models import Record
from stores.models import Store

_COOKIE = settings.OWNER_REFRESH_COOKIE
_COOKIE_PATH = settings.OWNER_REFRESH_COOKIE_PATH
_COOKIE_SAMESITE = settings.OWNER_REFRESH_COOKIE_SAMESITE
_REFRESH_MAX_AGE = int(settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME'].total_seconds())
_REFRESH_LIFETIME = settings.SIMPLE_JWT['REFRESH_TOKEN_LIFETIME']
_USER_ID_CLAIM = settings.SIMPLE_JWT.get('USER_ID_CLAIM', 'user_id')


# ─── 쿠키 헬퍼 ────────────────────────────────────────────────────────────────

def _set_refresh_cookie(response, refresh_token: str) -> None:
    """응답 객체에 owner_refresh HttpOnly 쿠키를 설정한다."""
    response.set_cookie(
        key=_COOKIE,
        value=refresh_token,
        max_age=_REFRESH_MAX_AGE,
        httponly=True,
        secure=not settings.DEBUG,   # 개발: False(HTTP 허용), 운영: True(HTTPS 전용)
        samesite=_COOKIE_SAMESITE,
        path=_COOKIE_PATH,
    )


def _delete_refresh_cookie(response) -> None:
    """응답 객체에서 owner_refresh 쿠키를 제거한다."""
    response.delete_cookie(
        key=_COOKIE,
        path=_COOKIE_PATH,
        samesite=_COOKIE_SAMESITE,
    )


# ─── JWT 헬퍼 ─────────────────────────────────────────────────────────────────

def _extract_jti(raw_token: str) -> str | None:
    """
    서명 검증 없이 JWT payload 에서 jti 를 추출한다.

    Reuse Detection 은 DB 에서 jti 로 세션을 조회한 뒤 판단하므로
    서명 검증은 그 이후 RefreshToken(raw_token) 호출 시 수행된다.
    """
    try:
        parts = raw_token.split('.')
        if len(parts) != 3:
            return None
        # Base64URL 패딩 보정 후 디코딩
        padded = parts[1] + '=' * (-len(parts[1]) % 4)
        payload = json.loads(base64.urlsafe_b64decode(padded))
        return str(payload.get('jti', '')) or None
    except Exception:
        return None


# ─── 인증 뷰 ──────────────────────────────────────────────────────────────────

class OwnerLoginView(TokenObtainPairView):
    """
    POST /api/v1/owner/auth/login
    body: { "email": "...", "password": "..." }
    response body: { "access": "...", "user": { ... } }
    response cookie: owner_refresh (HttpOnly)

    owner 계정 외에는 400.
    로그인 성공 시 AuthSession 을 새로 생성한다.
    """
    serializer_class = OwnerLoginSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == http_status.HTTP_200_OK:
            raw_refresh = response.data.pop('refresh', None)
            if raw_refresh:
                _set_refresh_cookie(response, raw_refresh)
                self._create_session(raw_refresh)
        return response

    @staticmethod
    def _create_session(raw_refresh: str) -> None:
        try:
            token_obj = RefreshToken(raw_refresh)
            jti = str(token_obj['jti'])
            user_id = token_obj.payload.get(_USER_ID_CLAIM)
            user = User.objects.get(pk=user_id)
            AuthSession.objects.create(
                user=user,
                jti=jti,
                expires_at=timezone.now() + _REFRESH_LIFETIME,
            )
        except Exception:
            pass  # 세션 생성 실패가 로그인 자체를 막아선 안 됨


class OwnerCookieTokenRefreshView(APIView):
    """
    POST /api/v1/owner/auth/refresh

    Phase 3 Rotation + Reuse Detection 흐름:
    1. 쿠키에서 raw refresh token 추출
    2. jti 를 서명 검증 없이 추출 → AuthSession 조회
    3. AuthSession.revoked_at 이 이미 설정돼 있으면 Reuse Detection 발동
       → 해당 user 의 모든 활성 세션 즉시 폐기 + 401
    4. 정상 세션이면 simplejwt 로 토큰 유효성 검증
    5. 새 refresh token 발급 → 구 세션 revoke, 신 세션 생성 (atomic)
    6. 구 토큰 블랙리스트 등록 (방어 심층)
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        raw_token = request.COOKIES.get(_COOKIE)
        if not raw_token:
            return Response({'detail': '인증이 필요합니다.'}, status=http_status.HTTP_401_UNAUTHORIZED)

        old_jti = _extract_jti(raw_token)
        if not old_jti:
            return Response({'detail': '인증이 필요합니다.'}, status=http_status.HTTP_401_UNAUTHORIZED)

        now = timezone.now()

        # ── 1. AuthSession 조회 ──────────────────────────────────────────────
        try:
            session = AuthSession.objects.select_related('user').get(jti=old_jti)
        except AuthSession.DoesNotExist:
            return Response({'detail': '인증이 필요합니다.'}, status=http_status.HTTP_401_UNAUTHORIZED)

        # ── 2. Reuse Detection ───────────────────────────────────────────────
        if session.revoked_at is not None:
            # 이미 폐기된 jti 재사용 → 토큰 탈취 가능성
            # 해당 유저의 모든 활성 세션을 즉시 전부 폐기
            AuthSession.objects.filter(
                user=session.user, revoked_at__isnull=True
            ).update(revoked_at=now)
            return Response(
                {'detail': '보안 이슈가 감지되었습니다. 다시 로그인해 주세요.'},
                status=http_status.HTTP_401_UNAUTHORIZED,
            )

        # ── 3. simplejwt 토큰 유효성 검증 (서명 + 만료 + 블랙리스트) ─────────
        try:
            old_token_obj = RefreshToken(raw_token)
        except TokenError:
            # 만료됐거나 서명 불일치 → 세션도 정리
            AuthSession.objects.filter(jti=old_jti, revoked_at__isnull=True).update(revoked_at=now)
            return Response({'detail': '인증이 필요합니다.'}, status=http_status.HTTP_401_UNAUTHORIZED)

        # ── 4. 새 토큰 생성 ──────────────────────────────────────────────────
        user = session.user
        new_refresh_obj = RefreshToken.for_user(user)
        new_jti = str(new_refresh_obj['jti'])

        # ── 5. 구 세션 revoke + 신 세션 생성 (atomic) ────────────────────────
        with transaction.atomic():
            session.revoked_at = now
            session.last_used_at = now
            session.save(update_fields=['revoked_at', 'last_used_at'])

            AuthSession.objects.create(
                user=user,
                jti=new_jti,
                previous_jti=old_jti,
                expires_at=now + _REFRESH_LIFETIME,
                last_used_at=now,
            )

        # ── 6. 구 토큰 블랙리스트 등록 (방어 심층) ───────────────────────────
        try:
            old_token_obj.blacklist()
        except Exception:
            pass

        response = Response({'access': str(new_refresh_obj.access_token)})
        _set_refresh_cookie(response, str(new_refresh_obj))
        return response


class OwnerLogoutView(APIView):
    """
    POST /api/v1/owner/auth/logout
    - 현재 기기의 AuthSession 폐기
    - simplejwt 블랙리스트 등록
    - 클라이언트 쿠키 삭제
    """
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def post(self, request):
        raw_token = request.COOKIES.get(_COOKIE)
        if raw_token:
            old_jti = _extract_jti(raw_token)
            if old_jti:
                AuthSession.objects.filter(
                    jti=old_jti, revoked_at__isnull=True
                ).update(revoked_at=timezone.now())
            try:
                RefreshToken(raw_token).blacklist()
            except TokenError:
                pass

        response = Response({'detail': '로그아웃 되었습니다.'})
        _delete_refresh_cookie(response)
        return response


class OwnerLogoutAllView(APIView):
    """
    POST /api/v1/owner/auth/logout-all
    해당 유저의 모든 활성 AuthSession 을 한 번에 폐기한다.
    현재 기기 포함 모든 기기에서 로그아웃.
    """
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def post(self, request):
        now = timezone.now()
        revoked = AuthSession.objects.filter(
            user=request.user, revoked_at__isnull=True
        ).update(revoked_at=now)

        response = Response({
            'detail': f'모든 기기에서 로그아웃 되었습니다.',
            'revoked_sessions': revoked,
        })
        _delete_refresh_cookie(response)
        return response


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        serializer.save(user_type='owner')


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get_object(self):
        return self.request.user


class OwnerProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = OwnerProfileUpdateSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get_object(self):
        profile, _ = OwnerProfile.objects.get_or_create(user=self.request.user)
        return profile


class DashboardStatsView(APIView):
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request):
        user = request.user
        now = timezone.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        stores_qs = Store.objects.filter(owner=user)
        records_qs = Record.objects.filter(store__owner=user)

        return Response({
            'total_stores': stores_qs.count(),
            'active_stores': stores_qs.filter(is_active=True).count(),
            'total_records': records_qs.count(),
            'pending_records': records_qs.filter(status='pending').count(),
            'monthly_new_stores': stores_qs.filter(created_at__gte=month_start).count(),
            'monthly_new_records': records_qs.filter(created_at__gte=month_start).count(),
        })


# ─── 레거시 경로 deprecation ──────────────────────────────────────────────────
#
# /api/accounts/* 경로는 /api/v1/owner/* 로 이전됐습니다.
# 아래 Legacy* 클래스는 기존 경로를 유지하면서 응답에 Deprecation: true 헤더를
# 추가해 클라이언트가 경로 변경을 감지할 수 있게 합니다.


class _DeprecatedMixin:
    """응답 헤더에 Deprecation: true 를 삽입하는 믹스인."""

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Deprecation'] = 'true'
        return response


class LegacyOwnerLoginView(_DeprecatedMixin, OwnerLoginView):
    pass


class LegacyTokenRefreshView(_DeprecatedMixin, TokenRefreshView):
    # ⚠ 보안 갭: request body 로 refresh 토큰을 받으므로 XSS 시 탈취 가능.
    # 신규 엔드포인트(/api/v1/owner/auth/refresh/)는 HttpOnly 쿠키를 사용.
    # 쿠키 path 가 /api/v1/owner/auth 로 제한되어 있어 이 경로에서 쿠키 수신 불가.
    # Phase 2 액션: OWNER_REFRESH_COOKIE_PATH 를 /api/ 로 확장하거나 이 엔드포인트 제거.
    pass


class LegacyRegisterView(_DeprecatedMixin, RegisterView):
    pass


class LegacyMeView(_DeprecatedMixin, MeView):
    pass


class LegacyOwnerProfileView(_DeprecatedMixin, OwnerProfileView):
    pass


class LegacyDashboardStatsView(_DeprecatedMixin, DashboardStatsView):
    pass
