"""
accounts.tests.test_auth
─────────────────────────
인증(JWT) + 권한(IsOwner) + /me 엔드포인트 테스트.
"""

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

from accounts.models import AuthSession

User = get_user_model()


class _ThrottleResetMixin:
    """각 테스트 실행 전 throttle 캐시를 초기화해 429 오류를 방지한다."""

    def setUp(self):
        cache.clear()
        super().setUp()


def make_owner(email='owner@example.com', password='secret-pw-1234', nickname='사장'):
    return User.objects.create_user(
        email=email, password=password,
        user_type=User.UserType.OWNER, nickname=nickname,
    )


def make_visitor(email='visitor@example.com', password='secret-pw-1234'):
    return User.objects.create_user(
        email=email, password=password, user_type=User.UserType.VISITOR,
    )


def _do_login(client, user, password='secret-pw-1234'):
    """로그인 후 응답 객체를 반환 (access + 쿠키 포함)."""
    return client.post(
        reverse('owner-auth-login'),
        {'email': user.email, 'password': password},
        format='json',
    )


class OwnerLoginTests(_ThrottleResetMixin, APITestCase):
    URL = reverse('owner-auth-login')

    def test_owner_login_response_body(self):
        """응답 body에 access·user 있고 refresh 없어야 함 (쿠키로 이동)."""
        owner = make_owner()
        res = _do_login(self.client, owner)
        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        data = res.json()
        self.assertIn('access', data)
        self.assertNotIn('refresh', data)
        self.assertEqual(data['user']['email'], owner.email)
        self.assertEqual(data['user']['user_type'], 'owner')
        self.assertEqual(data['user']['uuid'], str(owner.uuid))

    def test_owner_login_sets_httponly_cookie(self):
        """로그인 성공 시 owner_refresh HttpOnly 쿠키가 설정돼야 함."""
        owner = make_owner()
        res = _do_login(self.client, owner)
        self.assertIn('owner_refresh', res.cookies)
        cookie = res.cookies['owner_refresh']
        self.assertTrue(cookie['httponly'])
        self.assertEqual(cookie['path'], '/api/v1/owner/auth')
        self.assertEqual(cookie['samesite'], 'Lax')

    def test_visitor_login_rejected(self):
        visitor = make_visitor()
        res = _do_login(self.client, visitor)
        self.assertEqual(res.status_code, http_status.HTTP_400_BAD_REQUEST)

    def test_wrong_password_returns_401(self):
        owner = make_owner()
        res = self.client.post(self.URL, {
            'email': owner.email, 'password': 'WRONG',
        }, format='json')
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_unknown_email_returns_401(self):
        res = self.client.post(self.URL, {
            'email': 'nope@example.com', 'password': 'whatever',
        }, format='json')
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)


class MeViewTests(_ThrottleResetMixin, APITestCase):
    URL = reverse('owner-me')

    def _login_as(self, user, password='secret-pw-1234'):
        res = _do_login(self.client, user, password)
        return res.json()['access']

    def test_returns_user_info(self):
        owner = make_owner()
        token = self._login_as(owner)
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=f'Bearer {token}')
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data['email'], owner.email)
        self.assertEqual(data['user_type'], 'owner')
        self.assertEqual(data['uuid'], str(owner.uuid))

    def test_no_token_returns_401(self):
        res = self.client.get(self.URL)
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)

    def test_invalid_token_returns_401(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION='Bearer not-a-real-token')
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)


class CookieTokenRefreshTests(_ThrottleResetMixin, APITestCase):
    """쿠키 기반 refresh 테스트."""

    REFRESH_URL = reverse('owner-auth-refresh')

    def setUp(self):
        super().setUp()
        self.owner = make_owner()
        login_res = _do_login(self.client, self.owner)
        self.refresh_cookie = login_res.cookies['owner_refresh'].value
        self.access = login_res.json()['access']
        self.client.cookies.clear()

    def _post_refresh(self, cookie_value=None):
        if cookie_value is not None:
            self.client.cookies['owner_refresh'] = cookie_value
        return self.client.post(self.REFRESH_URL, format='json')

    def test_cookie_refresh_returns_new_access(self):
        res = self._post_refresh(self.refresh_cookie)
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertIn('access', data)
        self.assertNotEqual(data['access'], self.access)

    def test_cookie_refresh_rotates_cookie(self):
        """ROTATE_REFRESH_TOKENS=True이므로 응답에 새 쿠키가 있어야 함."""
        res = self._post_refresh(self.refresh_cookie)
        self.assertEqual(res.status_code, 200)
        self.assertIn('owner_refresh', res.cookies)
        new_cookie = res.cookies['owner_refresh'].value
        self.assertNotEqual(new_cookie, self.refresh_cookie)

    def test_no_cookie_returns_401(self):
        res = self.client.post(self.REFRESH_URL, format='json')
        self.assertEqual(res.status_code, 401)

    def test_invalid_cookie_returns_401(self):
        res = self._post_refresh('totally-invalid-token')
        self.assertEqual(res.status_code, 401)

    def test_body_refresh_no_longer_accepted(self):
        """body로 refresh를 보내도 쿠키가 없으면 401 (body 무시)."""
        res = self.client.post(
            self.REFRESH_URL,
            {'refresh': self.refresh_cookie},
            format='json',
        )
        self.assertEqual(res.status_code, 401)


class OwnerLogoutTests(_ThrottleResetMixin, APITestCase):
    """로그아웃: 서버 blacklist 등록 + 쿠키 삭제."""

    LOGOUT_URL = reverse('owner-auth-logout')
    REFRESH_URL = reverse('owner-auth-refresh')

    def setUp(self):
        super().setUp()
        self.owner = make_owner()
        login_res = _do_login(self.client, self.owner)
        self.access = login_res.json()['access']
        self.refresh_cookie = login_res.cookies['owner_refresh'].value

    def _auth(self):
        return f'Bearer {self.access}'

    def test_logout_returns_200(self):
        self.client.cookies['owner_refresh'] = self.refresh_cookie
        res = self.client.post(self.LOGOUT_URL, HTTP_AUTHORIZATION=self._auth())
        self.assertEqual(res.status_code, 200)

    def test_logout_deletes_cookie(self):
        """로그아웃 응답이 owner_refresh 쿠키를 만료시켜야 함."""
        self.client.cookies['owner_refresh'] = self.refresh_cookie
        res = self.client.post(self.LOGOUT_URL, HTTP_AUTHORIZATION=self._auth())
        self.assertEqual(res.status_code, 200)
        cookie = res.cookies.get('owner_refresh')
        self.assertIsNotNone(cookie)
        self.assertEqual(cookie['max-age'], 0)

    def test_logout_blacklists_refresh_token(self):
        """로그아웃 후 같은 refresh 쿠키로 재사용 불가."""
        self.client.cookies['owner_refresh'] = self.refresh_cookie
        self.client.post(self.LOGOUT_URL, HTTP_AUTHORIZATION=self._auth())

        self.client.cookies['owner_refresh'] = self.refresh_cookie
        res = self.client.post(self.REFRESH_URL, format='json')
        self.assertEqual(res.status_code, 401)

    def test_logout_requires_auth(self):
        res = self.client.post(self.LOGOUT_URL)
        self.assertEqual(res.status_code, 401)

    def test_logout_rejects_visitor(self):
        from rest_framework_simplejwt.tokens import RefreshToken as RT
        visitor = make_visitor()
        visitor_token = str(RT.for_user(visitor).access_token)
        res = self.client.post(
            self.LOGOUT_URL,
            HTTP_AUTHORIZATION=f'Bearer {visitor_token}',
        )
        self.assertEqual(res.status_code, 403)


class OwnerAccountDeleteTests(_ThrottleResetMixin, APITestCase):
    """계정 비활성화: 현재 owner 세션 폐기 + 쿠키 삭제."""

    URL = reverse('owner-account')

    def setUp(self):
        super().setUp()
        self.owner = make_owner(email='delete-me@example.com')
        login_res = _do_login(self.client, self.owner)
        self.access = login_res.json()['access']
        self.refresh_cookie = login_res.cookies['owner_refresh'].value

    def test_delete_deactivates_account(self):
        self.client.cookies['owner_refresh'] = self.refresh_cookie
        res = self.client.delete(
            self.URL,
            HTTP_AUTHORIZATION=f'Bearer {self.access}',
        )

        self.assertEqual(res.status_code, http_status.HTTP_204_NO_CONTENT)
        self.owner.refresh_from_db()
        self.assertFalse(self.owner.is_active)

    def test_delete_revokes_sessions_and_cookie(self):
        self.client.cookies['owner_refresh'] = self.refresh_cookie
        res = self.client.delete(
            self.URL,
            HTTP_AUTHORIZATION=f'Bearer {self.access}',
        )

        self.assertEqual(
            AuthSession.objects.filter(user=self.owner, revoked_at__isnull=True).count(),
            0,
        )
        cookie = res.cookies.get('owner_refresh')
        self.assertIsNotNone(cookie)
        self.assertEqual(cookie['max-age'], 0)

    def test_delete_requires_auth(self):
        res = self.client.delete(self.URL)
        self.assertEqual(res.status_code, http_status.HTTP_401_UNAUTHORIZED)


# ─────────────────────────────────────────────────
# 레거시 경로 — 보안 + Deprecation 헤더 테스트
# ─────────────────────────────────────────────────


def _visitor_auth_header(client):
    from rest_framework_simplejwt.tokens import RefreshToken
    visitor = User.objects.create_user(
        email='legacy-visitor@example.com', password='pw',
        user_type=User.UserType.VISITOR,
    )
    return f'Bearer {str(RefreshToken.for_user(visitor).access_token)}'


class LegacyLoginTests(_ThrottleResetMixin, APITestCase):
    URL = '/api/accounts/login/'

    def test_owner_can_login_via_legacy_path(self):
        owner = make_owner()
        res = self.client.post(self.URL, {
            'email': owner.email, 'password': 'secret-pw-1234',
        }, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.json())
        self.assertNotIn('refresh', res.json())
        self.assertIn('owner_refresh', res.cookies)

    def test_visitor_login_rejected_at_legacy_path(self):
        visitor = make_visitor()
        res = self.client.post(self.URL, {
            'email': visitor.email, 'password': 'secret-pw-1234',
        }, format='json')
        self.assertEqual(res.status_code, 400)

    def test_legacy_login_has_deprecation_header(self):
        owner = make_owner()
        res = self.client.post(self.URL, {
            'email': owner.email, 'password': 'secret-pw-1234',
        }, format='json')
        self.assertEqual(res.get('Deprecation'), 'true')


class LegacyEndpointSecurityTests(_ThrottleResetMixin, APITestCase):
    """레거시 /api/accounts/* 엔드포인트: visitor 차단 + Deprecation 헤더."""

    def setUp(self):
        super().setUp()
        self.owner = make_owner()
        login = self.client.post('/api/accounts/login/', {
            'email': self.owner.email, 'password': 'secret-pw-1234',
        }, format='json').json()
        self.owner_auth = f'Bearer {login["access"]}'
        self.visitor_auth = _visitor_auth_header(self.client)

    def test_legacy_me_rejects_visitor(self):
        res = self.client.get('/api/accounts/me/', HTTP_AUTHORIZATION=self.visitor_auth)
        self.assertEqual(res.status_code, 403)

    def test_legacy_owner_profile_rejects_visitor(self):
        res = self.client.get('/api/accounts/me/profile/', HTTP_AUTHORIZATION=self.visitor_auth)
        self.assertEqual(res.status_code, 403)

    def test_legacy_dashboard_stats_rejects_visitor(self):
        res = self.client.get('/api/accounts/dashboard/stats/', HTTP_AUTHORIZATION=self.visitor_auth)
        self.assertEqual(res.status_code, 403)

    def test_legacy_endpoints_reject_unauthenticated(self):
        for url in ('/api/accounts/me/', '/api/accounts/me/profile/',
                    '/api/accounts/dashboard/stats/'):
            with self.subTest(url=url):
                res = self.client.get(url)
                self.assertEqual(res.status_code, 401)

    def _assert_deprecated(self, method, url, **kwargs):
        fn = getattr(self.client, method)
        res = fn(url, HTTP_AUTHORIZATION=self.owner_auth, **kwargs)
        self.assertEqual(
            res.get('Deprecation'), 'true',
            msg=f'{method.upper()} {url} 응답에 Deprecation: true 헤더 없음',
        )

    def test_me_has_deprecation_header(self):
        self._assert_deprecated('get', '/api/accounts/me/')

    def test_owner_profile_has_deprecation_header(self):
        self._assert_deprecated('get', '/api/accounts/me/profile/')

    def test_dashboard_stats_has_deprecation_header(self):
        self._assert_deprecated('get', '/api/accounts/dashboard/stats/')
