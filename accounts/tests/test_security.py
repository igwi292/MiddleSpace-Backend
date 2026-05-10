"""
accounts.tests.test_security
─────────────────────────────
보안 시나리오 자동화 테스트.

1. ReuseDetectionTests   : 이미 rotate된 refresh token 재사용 시 전 세션 폐기 + 401
2. IsOwnerIsolationTests : 다른 owner 데이터에 접근 불가, visitor 차단
3. AuthEventLoggingTests : 주요 인증 이벤트가 AuthEvent로 기록되는지 검증
4. RegisterApiTests      : 회원가입 API — email_verified=False, 환영 메일 토큰 생성
"""

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

from accounts.models import AuthEvent, AuthSession, EmailVerificationToken

User = get_user_model()


class _ThrottleResetMixin:
    """각 테스트 실행 전 throttle 캐시를 초기화해 429 오류를 방지한다."""

    def setUp(self):
        cache.clear()
        super().setUp()


# ─── 공통 헬퍼 ────────────────────────────────────────────────────────────────

def make_owner(email, password='secret-pw-1234', nickname='테스트사장'):
    return User.objects.create_user(
        email=email, password=password,
        user_type=User.UserType.OWNER, nickname=nickname,
    )


def do_login(client, user, password='secret-pw-1234'):
    return client.post(
        reverse('owner-auth-login'),
        {'email': user.email, 'password': password},
        format='json',
    )


# ─── 1. Reuse Detection ───────────────────────────────────────────────────────

class ReuseDetectionTests(_ThrottleResetMixin, APITestCase):
    """
    Refresh Token Reuse Detection 시나리오.

    공격 흐름:
      정상 유저가 로그인 → refresh_1 획득.
      공격자가 refresh_1 탈취 후 갱신 → refresh_2 획득.
      정상 유저가 refresh_1로 갱신 시도 → Reuse Detection 발동 → 모든 세션 폐기.
    """

    REFRESH_URL = reverse('owner-auth-refresh')

    def setUp(self):
        super().setUp()
        self.user = make_owner('reuse@example.com')
        login_res = do_login(self.client, self.user)
        self.cookie_1 = login_res.cookies['owner_refresh'].value
        self.client.cookies.clear()

    def _refresh(self, cookie):
        cache.clear()  # 각 refresh 호출 시 throttle 초기화
        self.client.cookies['owner_refresh'] = cookie
        return self.client.post(self.REFRESH_URL, format='json')

    def test_first_rotation_succeeds(self):
        """최초 갱신은 정상적으로 200이어야 한다."""
        res = self._refresh(self.cookie_1)
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.json())

    def test_reuse_detection_returns_401(self):
        """rotate된 이전 cookie를 재사용하면 401을 반환해야 한다."""
        self._refresh(self.cookie_1)        # 정상 갱신 → cookie_1 폐기
        res = self._refresh(self.cookie_1)  # 폐기된 cookie_1 재사용
        self.assertEqual(res.status_code, 401)

    def test_reuse_detection_revokes_new_session_too(self):
        """Reuse Detection 발동 시 신규 발급된 cookie_2도 사용 불가해야 한다."""
        res1 = self._refresh(self.cookie_1)
        cookie_2 = res1.cookies['owner_refresh'].value

        self._refresh(self.cookie_1)         # Reuse Detection 발동
        res3 = self._refresh(cookie_2)       # cookie_2도 폐기됐어야 함
        self.assertEqual(res3.status_code, 401)

    def test_reuse_detection_clears_all_db_sessions(self):
        """Reuse Detection 후 DB에 활성 AuthSession이 0개여야 한다."""
        self._refresh(self.cookie_1)         # 정상 갱신
        self._refresh(self.cookie_1)         # Reuse Detection 발동
        active_count = AuthSession.objects.filter(
            user=self.user, revoked_at__isnull=True
        ).count()
        self.assertEqual(active_count, 0)

    def test_reuse_detection_logs_event(self):
        """Reuse Detection 발동 시 AuthEvent(reuse_detected)가 기록돼야 한다."""
        self._refresh(self.cookie_1)         # 정상 갱신
        self._refresh(self.cookie_1)         # Reuse Detection 발동
        self.assertTrue(
            AuthEvent.objects.filter(
                user=self.user,
                event_type=AuthEvent.EventType.REUSE_DETECTED,
            ).exists()
        )


# ─── 2. IsOwner 데이터 격리 ───────────────────────────────────────────────────

class IsOwnerIsolationTests(_ThrottleResetMixin, APITestCase):
    """
    IsOwner 권한 검증: 다른 owner의 데이터는 볼 수 없고,
    visitor 계정은 owner 전용 API 전체를 사용할 수 없어야 한다.
    """

    ME_URL = reverse('owner-me')

    def _get_access(self, user, password='secret-pw-1234'):
        cache.clear()
        res = do_login(self.client, user, password)
        return res.json()['access']

    def test_unauthenticated_cannot_access_me(self):
        res = self.client.get(self.ME_URL)
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_invalid_token_cannot_access_me(self):
        res = self.client.get(
            self.ME_URL, HTTP_AUTHORIZATION='Bearer totally-fake-token'
        )
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_visitor_token_cannot_access_owner_me(self):
        """visitor access token으로 owner /me/ 접근 시 403."""
        from rest_framework_simplejwt.tokens import RefreshToken
        visitor = User.objects.create_user(
            email='visitor_iso@example.com', password='pw',
            user_type=User.UserType.VISITOR,
        )
        token = str(RefreshToken.for_user(visitor).access_token)
        res = self.client.get(
            self.ME_URL, HTTP_AUTHORIZATION=f'Bearer {token}'
        )
        self.assertEqual(res.status_code, http_status.HTTP_403_FORBIDDEN)

    def test_owner_me_returns_only_own_data(self):
        """owner1의 토큰으로 /me/ 조회 시 owner1 정보만 반환돼야 한다."""
        owner1 = make_owner('owner1_iso@example.com', nickname='사장1')
        owner2 = make_owner('owner2_iso@example.com', nickname='사장2')

        token1 = self._get_access(owner1)
        res = self.client.get(self.ME_URL, HTTP_AUTHORIZATION=f'Bearer {token1}')

        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['email'], owner1.email)
        self.assertEqual(data['nickname'], '사장1')
        self.assertNotEqual(data['email'], owner2.email)

    def test_owners_cannot_see_each_others_sessions(self):
        """owner1의 AuthSession이 owner2 눈에 노출되지 않는지 DB 레벨 검증."""
        owner1 = make_owner('sess1_iso@example.com')
        owner2 = make_owner('sess2_iso@example.com')

        cache.clear()
        do_login(self.client, owner1)
        cache.clear()
        do_login(self.client, owner2)

        owner1_sessions = AuthSession.objects.filter(user=owner1)
        owner2_sessions = AuthSession.objects.filter(user=owner2)

        self.assertFalse(
            owner1_sessions.filter(pk__in=owner2_sessions.values('pk')).exists()
        )

    def test_logout_all_only_revokes_own_sessions(self):
        """owner1이 logout-all 해도 owner2의 세션은 유효해야 한다."""
        owner1 = make_owner('la1_iso@example.com')
        owner2 = make_owner('la2_iso@example.com')

        cache.clear()
        login1 = do_login(self.client, owner1)
        cache.clear()
        do_login(self.client, owner2)

        token1 = login1.json()['access']

        self.client.post(
            reverse('owner-auth-logout-all'),
            HTTP_AUTHORIZATION=f'Bearer {token1}',
        )

        self.assertEqual(
            AuthSession.objects.filter(user=owner1, revoked_at__isnull=True).count(), 0
        )
        self.assertGreater(
            AuthSession.objects.filter(user=owner2, revoked_at__isnull=True).count(), 0
        )


# ─── 3. AuthEvent 로깅 ────────────────────────────────────────────────────────

class AuthEventLoggingTests(_ThrottleResetMixin, APITestCase):
    """주요 인증 이벤트가 AuthEvent 테이블에 기록되는지 검증."""

    def test_login_success_logs_event(self):
        owner = make_owner('log_ok@example.com')
        do_login(self.client, owner)
        self.assertTrue(
            AuthEvent.objects.filter(
                user=owner, event_type=AuthEvent.EventType.LOGIN_OK
            ).exists()
        )

    def test_login_failure_logs_event(self):
        owner = make_owner('log_fail@example.com')
        self.client.post(
            reverse('owner-auth-login'),
            {'email': owner.email, 'password': 'WRONG_PASSWORD'},
            format='json',
        )
        self.assertTrue(
            AuthEvent.objects.filter(
                user=owner, event_type=AuthEvent.EventType.LOGIN_FAIL
            ).exists()
        )

    def test_logout_logs_event(self):
        owner = make_owner('log_logout@example.com')
        login_res = do_login(self.client, owner)
        token = login_res.json()['access']
        self.client.cookies['owner_refresh'] = login_res.cookies['owner_refresh'].value

        self.client.post(
            reverse('owner-auth-logout'),
            HTTP_AUTHORIZATION=f'Bearer {token}',
        )
        self.assertTrue(
            AuthEvent.objects.filter(
                user=owner, event_type=AuthEvent.EventType.LOGOUT
            ).exists()
        )

    def test_token_refresh_logs_event(self):
        owner = make_owner('log_refresh@example.com')
        login_res = do_login(self.client, owner)
        self.client.cookies['owner_refresh'] = login_res.cookies['owner_refresh'].value

        cache.clear()  # refresh throttle 초기화
        self.client.post(reverse('owner-auth-refresh'), format='json')
        self.assertTrue(
            AuthEvent.objects.filter(
                user=owner, event_type=AuthEvent.EventType.TOKEN_REFRESH
            ).exists()
        )


# ─── 4. Register API ─────────────────────────────────────────────────────────

class RegisterApiTests(_ThrottleResetMixin, APITestCase):
    """
    POST /api/v1/owner/auth/register
    - email_verified=False 로 시작
    - 가입 환영 메일(이메일 인증 토큰 포함) 발송
    - AuthEvent(register) 기록
    """

    REGISTER_URL = '/api/v1/owner/auth/register/'

    def _register(self, email='new@example.com', password='StrongPass123!', nickname='새사장',
                  agreed_to_terms=True, agreed_to_privacy=True):
        return self.client.post(
            self.REGISTER_URL,
            {
                'email': email,
                'password': password,
                'nickname': nickname,
                'agreed_to_terms': agreed_to_terms,
                'agreed_to_privacy': agreed_to_privacy,
            },
            format='json',
        )

    def test_register_returns_201(self):
        res = self._register()
        self.assertEqual(res.status_code, http_status.HTTP_201_CREATED)

    def test_register_email_verified_false(self):
        """가입 직후 email_verified는 False여야 한다."""
        self._register(email='verify_false@example.com')
        user = User.objects.get(email='verify_false@example.com')
        self.assertFalse(user.email_verified)

    def test_register_user_type_is_owner(self):
        self._register(email='owner_type@example.com')
        user = User.objects.get(email='owner_type@example.com')
        self.assertEqual(user.user_type, User.UserType.OWNER)

    def test_register_sends_welcome_email(self):
        """가입 후 환영 이메일이 발송돼야 한다."""
        self._register(email='welcome_mail@example.com')
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('welcome_mail@example.com', mail.outbox[0].to)

    def test_register_creates_email_verification_token(self):
        """환영 이메일에 사용할 EmailVerificationToken이 생성돼야 한다."""
        self._register(email='token_check@example.com')
        user = User.objects.get(email='token_check@example.com')
        self.assertTrue(
            EmailVerificationToken.objects.filter(user=user, used_at__isnull=True).exists()
        )

    def test_public_email_verification_confirm_succeeds(self):
        """가입 직후 이메일 토큰은 로그인 없이 검증할 수 있어야 한다."""
        self._register(email='confirm_public@example.com')
        raw_token = mail.outbox[0].body.split('토큰: ')[1].split('\n')[0].strip()

        res = self.client.post(
            reverse('owner-verify-email-confirm'),
            {'token': raw_token},
            format='json',
        )

        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        user = User.objects.get(email='confirm_public@example.com')
        self.assertTrue(user.email_verified)

    def test_public_email_verification_request_by_email(self):
        """미로그인 상태에서도 email body로 인증 메일 재발송을 요청할 수 있다."""
        self._register(email='resend_public@example.com')
        mail.outbox.clear()

        res = self.client.post(
            reverse('owner-verify-email-request'),
            {'email': 'resend_public@example.com'},
            format='json',
        )

        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        self.assertEqual(len(mail.outbox), 1)
        self.assertIn('resend_public@example.com', mail.outbox[0].to)

    def test_register_logs_auth_event(self):
        self._register(email='event_log@example.com')
        user = User.objects.get(email='event_log@example.com')
        self.assertTrue(
            AuthEvent.objects.filter(
                user=user, event_type=AuthEvent.EventType.REGISTER
            ).exists()
        )

    def test_register_duplicate_email_rejected(self):
        self._register(email='dup@example.com')
        res = self._register(email='dup@example.com')
        self.assertEqual(res.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_register_short_password_rejected(self):
        res = self._register(password='short')
        self.assertEqual(res.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_register_without_terms_rejected(self):
        """이용약관 미동의 시 400을 반환해야 한다."""
        res = self._register(email='noterms@example.com', agreed_to_terms=False)
        self.assertEqual(res.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_register_without_privacy_rejected(self):
        """개인정보 처리방침 미동의 시 400을 반환해야 한다."""
        res = self._register(email='noprivacy@example.com', agreed_to_privacy=False)
        self.assertEqual(res.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_register_stores_agreed_at(self):
        """가입 완료 후 agreed_at 이 기록돼야 한다."""
        self._register(email='agreed_at@example.com')
        user = User.objects.get(email='agreed_at@example.com')
        self.assertIsNotNone(user.agreed_at)
        self.assertTrue(user.agreed_to_terms)
        self.assertTrue(user.agreed_to_privacy)
