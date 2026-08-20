"""
accounts.views
──────────────
인증 / 프로필 / 대시보드 뷰.
"""

import base64
import hashlib
import json
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, permissions, status as http_status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.models import AuthEvent, AuthSession, EmailVerificationToken, OwnerProfile, PasswordResetToken, User
from accounts.permissions import IsOwner
from accounts.throttles import (
    EmailVerificationThrottle,
    LoginThrottle,
    PasswordResetThrottle,
    RefreshThrottle,
    RegisterThrottle,
)
from accounts.serializers import (
    EmailVerificationConfirmSerializer,
    EmailVerificationRequestSerializer,
    OwnerLoginSerializer,
    OwnerProfileUpdateSerializer,
    PasswordChangeSerializer,
    PasswordResetConfirmSerializer,
    PasswordResetRequestSerializer,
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

_PASSWORD_RESET_TTL = timedelta(hours=1)
_EMAIL_VERIFY_TTL = timedelta(hours=24)


# ─── 감사 로그 헬퍼 ──────────────────────────────────────────────────────────

def _get_client_ip(request) -> str | None:
    x_forwarded = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded:
        return x_forwarded.split(',')[0].strip()
    return request.META.get('REMOTE_ADDR') or None


def _log_event(request, event_type, user=None, **extra_data) -> None:
    """AuthEvent 로그를 비차단으로 기록한다. 실패해도 인증 흐름에 영향 없음."""
    try:
        AuthEvent.objects.create(
            user=user,
            event_type=event_type,
            ip_address=_get_client_ip(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:256],
            extra=extra_data,
        )
    except Exception:
        pass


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


# ─── 일회용 토큰 헬퍼 ─────────────────────────────────────────────────────────

def _hash_token(raw: str) -> str:
    """원본 토큰을 SHA-256 으로 해시한다. DB에는 해시만 저장."""
    return hashlib.sha256(raw.encode()).hexdigest()


def _make_token() -> tuple[str, str]:
    """(raw_token, token_hash) 쌍을 반환한다."""
    raw = secrets.token_urlsafe(32)
    return raw, _hash_token(raw)


def _revoke_all_sessions(user) -> int:
    """유저의 모든 활성 AuthSession 을 즉시 폐기한다. 비밀번호 변경/재설정 시 호출."""
    return AuthSession.objects.filter(
        user=user, revoked_at__isnull=True,
    ).update(revoked_at=timezone.now())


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
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        try:
            response = super().post(request, *args, **kwargs)
        except Exception:
            email = request.data.get('email', '')
            user = User.objects.filter(email=email).first() if email else None
            _log_event(request, AuthEvent.EventType.LOGIN_FAIL, user=user)
            raise

        if response.status_code == http_status.HTTP_200_OK:
            raw_refresh = response.data.pop('refresh', None)
            if raw_refresh:
                _set_refresh_cookie(response, raw_refresh)
                self._create_session(raw_refresh)
            user_email = (response.data.get('user') or {}).get('email')
            user = User.objects.filter(email=user_email).first() if user_email else None
            _log_event(request, AuthEvent.EventType.LOGIN_OK, user=user)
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
    throttle_classes = [RefreshThrottle]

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
            _log_event(request, AuthEvent.EventType.REUSE_DETECTED, user=session.user, jti=old_jti)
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

        _log_event(request, AuthEvent.EventType.TOKEN_REFRESH, user=user)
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

        _log_event(request, AuthEvent.EventType.LOGOUT, user=request.user)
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

        _log_event(request, AuthEvent.EventType.LOGOUT_ALL, user=request.user, revoked_sessions=revoked)
        response = Response({
            'detail': '모든 기기에서 로그아웃 되었습니다.',
            'revoked_sessions': revoked,
        })
        _delete_refresh_cookie(response)
        return response


class RegisterView(generics.CreateAPIView):
    """
    POST /api/v1/owner/auth/register
    - email_verified=False 로 계정 생성
    - 가입 환영 메일(이메일 인증 토큰 포함) 발송
    """
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]
    throttle_classes = [RegisterThrottle]

    def perform_create(self, serializer):
        user = serializer.save(user_type='owner', email_verified=False)
        self._send_welcome_email(user)
        _log_event(self.request, AuthEvent.EventType.REGISTER, user=user)

    @staticmethod
    def _send_welcome_email(user) -> None:
        try:
            # 기존 미사용 토큰 무효화
            EmailVerificationToken.objects.filter(user=user, used_at__isnull=True).update(
                used_at=timezone.now(),
            )
            raw, token_hash = _make_token()
            EmailVerificationToken.objects.create(
                user=user,
                token_hash=token_hash,
                expires_at=timezone.now() + _EMAIL_VERIFY_TTL,
            )
            send_mail(
                subject='[복북] 가입을 환영합니다! 이메일을 인증해 주세요.',
                message=(
                    f'안녕하세요, {user.nickname or user.email}님!\n\n'
                    f'복북에 오신 것을 환영합니다.\n\n'
                    f'아래 토큰으로 이메일 인증을 완료해 주세요.\n\n'
                    f'토큰: {raw}\n\n'
                    f'유효 시간: 24시간\n\n'
                    f'본인이 가입하지 않은 경우 이 메일을 무시해 주세요.'
                ),
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[user.email],
                fail_silently=True,  # 메일 실패가 가입을 막지 않도록
            )
        except Exception:
            pass


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get_object(self):
        return self.request.user


class OwnerAccountView(APIView):
    """
    DELETE /api/v1/owner/account/
    현재 owner 계정을 비활성화하고 모든 세션을 폐기한다.
    """
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def delete(self, request):
        user = request.user
        _revoke_all_sessions(user)
        user.is_active = False
        user.save(update_fields=['is_active'])
        _log_event(request, AuthEvent.EventType.LOGOUT_ALL, user=user, account_deactivated=True)

        response = Response(status=http_status.HTTP_204_NO_CONTENT)
        _delete_refresh_cookie(response)
        return response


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


# ─── Phase 4: 비밀번호 변경/재설정 + 이메일 인증 ─────────────────────────────


class PasswordChangeView(APIView):
    """
    POST /api/v1/owner/auth/password/change/
    로그인 상태에서 현재 비밀번호 확인 후 변경.
    완료 후 모든 AuthSession 폐기 (현재 기기 포함).
    """
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        if not user.check_password(serializer.validated_data['current_password']):
            return Response(
                {'detail': '현재 비밀번호가 올바르지 않습니다.'},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        _revoke_all_sessions(user)
        _log_event(request, AuthEvent.EventType.PASSWORD_CHANGED, user=user)

        response = Response({'detail': '비밀번호가 변경되었습니다. 다시 로그인해 주세요.'})
        _delete_refresh_cookie(response)
        return response


class PasswordResetRequestView(APIView):
    """
    POST /api/v1/owner/auth/password/reset/request/
    이메일 주소로 비밀번호 재설정 토큰을 발송한다.
    존재하지 않는 이메일도 동일한 200 응답 (이메일 열거 공격 방지).
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        email = serializer.validated_data['email']
        try:
            user = User.objects.get(email=email, user_type=User.UserType.OWNER, is_active=True)
        except User.DoesNotExist:
            # 이메일 존재 여부를 노출하지 않는다
            return Response({'detail': '입력한 이메일로 안내 메일을 발송했습니다.'})

        # 기존 미사용 토큰 무효화 후 새 토큰 발급
        PasswordResetToken.objects.filter(user=user, used_at__isnull=True).update(
            used_at=timezone.now(),
        )
        raw, token_hash = _make_token()
        PasswordResetToken.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + _PASSWORD_RESET_TTL,
        )

        send_mail(
            subject='[복북] 비밀번호 재설정 안내',
            message=(
                f'안녕하세요, {user.nickname or user.email}님.\n\n'
                f'아래 토큰을 사용해 비밀번호를 재설정하세요.\n\n'
                f'토큰: {raw}\n\n'
                f'유효 시간: 1시간\n\n'
                f'본인이 요청하지 않은 경우 이 메일을 무시하세요.'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[email],
            fail_silently=False,
        )

        return Response({'detail': '입력한 이메일로 안내 메일을 발송했습니다.'})


class PasswordResetConfirmView(APIView):
    """
    POST /api/v1/owner/auth/password/reset/confirm/
    토큰과 새 비밀번호를 받아 재설정을 완료한다.
    완료 후 모든 AuthSession 폐기.
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [PasswordResetThrottle]

    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token_hash = _hash_token(serializer.validated_data['token'])
        try:
            token_obj = PasswordResetToken.objects.select_related('user').get(
                token_hash=token_hash,
                used_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
        except PasswordResetToken.DoesNotExist:
            return Response(
                {'detail': '유효하지 않거나 만료된 토큰입니다.'},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        user = token_obj.user
        user.set_password(serializer.validated_data['new_password'])
        user.save(update_fields=['password'])

        token_obj.used_at = timezone.now()
        token_obj.save(update_fields=['used_at'])

        _revoke_all_sessions(user)
        _log_event(request, AuthEvent.EventType.PASSWORD_RESET, user=user)

        return Response({'detail': '비밀번호가 재설정되었습니다. 새 비밀번호로 로그인해 주세요.'})


class EmailVerificationRequestView(APIView):
    """
    POST /api/v1/owner/auth/verify-email/request/
    로그인된 유저 또는 email body를 기준으로 이메일 인증 토큰을 발송한다.
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [EmailVerificationThrottle]

    def post(self, request):
        if request.user and request.user.is_authenticated:
            if request.user.user_type != User.UserType.OWNER:
                return Response(
                    {'detail': 'owner 계정만 사용할 수 있습니다.'},
                    status=http_status.HTTP_403_FORBIDDEN,
                )
            user = request.user
        else:
            serializer = EmailVerificationRequestSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            email = serializer.validated_data.get('email')
            user = User.objects.filter(
                email=email,
                user_type=User.UserType.OWNER,
                is_active=True,
            ).first()
            if user is None:
                return Response({'detail': '인증 메일이 발송되었습니다.'})

        if user.email_verified:
            return Response({'detail': '인증 메일이 발송되었습니다.'})

        EmailVerificationToken.objects.filter(user=user, used_at__isnull=True).update(
            used_at=timezone.now(),
        )
        raw, token_hash = _make_token()
        EmailVerificationToken.objects.create(
            user=user,
            token_hash=token_hash,
            expires_at=timezone.now() + _EMAIL_VERIFY_TTL,
        )

        send_mail(
            subject='[복북] 이메일 인증 안내',
            message=(
                f'안녕하세요, {user.nickname or user.email}님.\n\n'
                f'아래 토큰으로 이메일을 인증해 주세요.\n\n'
                f'토큰: {raw}\n\n'
                f'유효 시간: 24시간'
            ),
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=[user.email],
            fail_silently=False,
        )

        return Response({'detail': '인증 메일이 발송되었습니다.'})


class EmailVerificationConfirmView(APIView):
    """
    POST /api/v1/owner/auth/verify-email/confirm/
    토큰을 검증해 email_verified=True 로 표시한다.
    + 성공 시 access 토큰 반환 및 refresh 토큰 쿠키 설정 (자동 로그인)
    """
    permission_classes = [permissions.AllowAny]
    throttle_classes = [EmailVerificationThrottle]

    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        token_hash = _hash_token(serializer.validated_data['token'])
        try:
            token_obj = EmailVerificationToken.objects.select_related('user').get(
                token_hash=token_hash,
                used_at__isnull=True,
                expires_at__gt=timezone.now(),
            )
        except EmailVerificationToken.DoesNotExist:
            return Response(
                {'detail': '유효하지 않거나 만료된 토큰입니다.'},
                status=http_status.HTTP_400_BAD_REQUEST,
            )

        user = token_obj.user
        if user.user_type != User.UserType.OWNER or not user.is_active:
            return Response(
                {'detail': '유효하지 않거나 만료된 토큰입니다.'},
                status=http_status.HTTP_400_BAD_REQUEST,
            )
        user.email_verified = True
        user.save(update_fields=['email_verified'])

        token_obj.used_at = timezone.now()
        token_obj.save(update_fields=['used_at'])

        _log_event(request, AuthEvent.EventType.EMAIL_VERIFIED, user=user)

        # ==========================================
        # 추가된 자동 로그인 로직
        # ==========================================
        
        # 1. 인증된 유저를 바탕으로 JWT 토큰 발급
        refresh_obj = RefreshToken.for_user(user)
        raw_refresh = str(refresh_obj)
        access_token = str(refresh_obj.access_token)

        # 2. DB에 로그인 세션 기록 (파일 내 OwnerLoginView의 헬퍼 함수 재사용)
        OwnerLoginView._create_session(raw_refresh)

        # 3. 응답 바디(Body)에 메시지와 Access Token 담기
        response = Response({
            'detail': '이메일 인증이 완료되었습니다.',
            'access': access_token
        })

        # 4. 쿠키(Cookie)에 Refresh Token 설정 (파일 내 헬퍼 함수 재사용)
        _set_refresh_cookie(response, raw_refresh)

        return response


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


class LegacyRegisterView(_DeprecatedMixin, RegisterView):
    pass


class LegacyMeView(_DeprecatedMixin, MeView):
    pass


class LegacyOwnerProfileView(_DeprecatedMixin, OwnerProfileView):
    pass


class LegacyDashboardStatsView(_DeprecatedMixin, DashboardStatsView):
    pass
