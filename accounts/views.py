"""
accounts.views
──────────────
인증 / 프로필 / 대시보드 뷰.
"""

from django.conf import settings
from django.utils import timezone
from rest_framework import generics, permissions, status as http_status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.models import OwnerProfile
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


class OwnerLoginView(TokenObtainPairView):
    """
    POST /api/v1/owner/auth/login
    body: { "email": "...", "password": "..." }
    response body: { "access": "...", "user": { ... } }
    response cookie: owner_refresh (HttpOnly)

    owner 계정 외에는 400.
    """
    serializer_class = OwnerLoginSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == http_status.HTTP_200_OK:
            refresh_token = response.data.pop('refresh', None)
            if refresh_token:
                _set_refresh_cookie(response, refresh_token)
        return response


class OwnerCookieTokenRefreshView(APIView):
    """
    POST /api/v1/owner/auth/refresh
    쿠키(owner_refresh)에서 refresh token을 읽어 새 access token을 발급한다.
    ROTATE_REFRESH_TOKENS=True이므로 refresh 쿠키도 갱신된다.
    """
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        refresh_token = request.COOKIES.get(_COOKIE)
        if not refresh_token:
            return Response(
                {'detail': '인증이 필요합니다.'},
                status=http_status.HTTP_401_UNAUTHORIZED,
            )

        serializer = TokenRefreshSerializer(data={'refresh': refresh_token})
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError:
            return Response(
                {'detail': '인증이 필요합니다.'},
                status=http_status.HTTP_401_UNAUTHORIZED,
            )

        response = Response({'access': serializer.validated_data['access']})

        # ROTATE_REFRESH_TOKENS=True 일 때 serializer가 새 refresh를 반환
        new_refresh = serializer.validated_data.get('refresh')
        if new_refresh:
            _set_refresh_cookie(response, new_refresh)

        return response


class OwnerLogoutView(APIView):
    """
    POST /api/v1/owner/auth/logout
    - 쿠키의 refresh token을 서버에서 blacklist 등록 (즉시 무효화)
    - 클라이언트 쿠키 삭제
    """
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def post(self, request):
        refresh_token = request.COOKIES.get(_COOKIE)
        if refresh_token:
            try:
                token = RefreshToken(refresh_token)
                token.blacklist()
            except TokenError:
                pass  # 이미 만료/무효 토큰 — 쿠키 삭제는 계속 진행

        response = Response({'detail': '로그아웃 되었습니다.'})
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
