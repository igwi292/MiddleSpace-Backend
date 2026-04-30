"""
accounts.tests
──────────────
인증(JWT) + 권한(IsOwner) + /me 엔드포인트 테스트.
"""

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

User = get_user_model()


def make_owner(email='owner@example.com', password='secret-pw-1234', nickname='사장'):
    return User.objects.create_user(
        email=email, password=password,
        user_type=User.UserType.OWNER, nickname=nickname,
    )


def make_visitor(email='visitor@example.com', password='secret-pw-1234'):
    return User.objects.create_user(
        email=email, password=password, user_type=User.UserType.VISITOR,
    )


class OwnerLoginTests(APITestCase):
    URL = reverse('owner-auth-login')

    def test_owner_login_returns_tokens_and_user(self):
        owner = make_owner()
        res = self.client.post(self.URL, {
            'email': owner.email, 'password': 'secret-pw-1234',
        }, format='json')
        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        data = res.json()
        self.assertIn('access', data)
        self.assertIn('refresh', data)
        self.assertEqual(data['user']['email'], owner.email)
        self.assertEqual(data['user']['user_type'], 'owner')
        self.assertEqual(data['user']['uuid'], str(owner.uuid))

    def test_visitor_login_rejected(self):
        visitor = make_visitor()
        res = self.client.post(self.URL, {
            'email': visitor.email, 'password': 'secret-pw-1234',
        }, format='json')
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


class MeViewTests(APITestCase):
    URL = reverse('owner-me')

    def _login_as(self, user, password='secret-pw-1234'):
        res = self.client.post(reverse('owner-auth-login'), {
            'email': user.email, 'password': password,
        }, format='json')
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


class TokenRefreshTests(APITestCase):
    URL = reverse('owner-auth-refresh')

    def test_refresh_returns_new_access(self):
        owner = make_owner()
        login = self.client.post(reverse('owner-auth-login'), {
            'email': owner.email, 'password': 'secret-pw-1234',
        }, format='json').json()
        res = self.client.post(self.URL, {'refresh': login['refresh']}, format='json')
        self.assertEqual(res.status_code, 200)
        self.assertIn('access', res.json())
