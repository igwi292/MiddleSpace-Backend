"""
stores.tests
────────────
Store 모델 grid 자동 채움 + 공개 API 테스트.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

from stores.models import Store, StoreQRCode, StoreQRCodeScan
from stores.serializers import StoreSerializer

User = get_user_model()


def make_owner(email='owner@example.com'):
    return User.objects.create_user(
        email=email, password='pw', user_type=User.UserType.OWNER,
    )


class StoreSaveAutoFillTests(TestCase):
    def setUp(self):
        self.owner = make_owner()

    def test_center_lat_fills_meters_per_deg(self):
        store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-1',
            center_lat=37.555,
            center_lng=126.922,
        )
        self.assertIsNotNone(store.m_per_deg_lat)
        self.assertIsNotNone(store.m_per_deg_lng)
        self.assertAlmostEqual(store.m_per_deg_lat, 111000, delta=500)
        self.assertAlmostEqual(store.m_per_deg_lng, 88300, delta=500)

    def test_no_center_no_autofill(self):
        store = Store.objects.create(
            owner=self.owner, name='테스트', slug='test-1',
        )
        self.assertIsNone(store.m_per_deg_lat)
        self.assertIsNone(store.m_per_deg_lng)

    def test_grid_origin_defaults_to_bbox_min(self):
        store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-2',
            center_lat=37.555,
            center_lng=126.922,
            bbox_min_lat=37.5550,
            bbox_max_lat=37.5575,
            bbox_min_lng=126.9220,
            bbox_max_lng=126.9250,
        )
        self.assertEqual(store.grid_origin_lat, 37.5550)
        self.assertEqual(store.grid_origin_lng, 126.9220)

    def test_explicit_grid_origin_preserved(self):
        store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-3',
            center_lat=37.555,
            center_lng=126.922,
            bbox_min_lat=37.5550,
            bbox_max_lat=37.5575,
            bbox_min_lng=126.9220,
            bbox_max_lng=126.9250,
            grid_origin_lat=37.5560,
            grid_origin_lng=126.9230,
        )
        self.assertEqual(store.grid_origin_lat, 37.5560)
        self.assertEqual(store.grid_origin_lng, 126.9230)

    def test_explicit_meters_per_deg_preserved(self):
        store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-4',
            center_lat=37.555,
            center_lng=126.922,
            m_per_deg_lat=111320.0,
            m_per_deg_lng=88370.5,
        )
        self.assertEqual(store.m_per_deg_lat, 111320.0)
        self.assertEqual(store.m_per_deg_lng, 88370.5)


class StoreHasGridTests(TestCase):
    def setUp(self):
        self.owner = make_owner()

    def test_has_grid_true_when_complete(self):
        store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-1',
            center_lat=37.555,
            center_lng=126.922,
            bbox_min_lat=37.5550,
            bbox_max_lat=37.5575,
            bbox_min_lng=126.9220,
            bbox_max_lng=126.9250,
        )
        self.assertTrue(store.has_grid)

    def test_has_grid_false_when_no_meta(self):
        store = Store.objects.create(
            owner=self.owner, name='없음', slug='none-1',
        )
        self.assertFalse(store.has_grid)


class StoreSerializerQRCodeTests(TestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-store',
        )

    @override_settings(PUBLIC_BASE_URL='https://beta.example.com')
    def test_public_url_uses_public_base_url(self):
        data = StoreSerializer(self.store).data
        self.assertEqual(data['public_url'], 'https://beta.example.com/s/hongdae-store')

    @override_settings(PUBLIC_BASE_URL='https://beta.example.com/')
    def test_public_url_strips_trailing_slash(self):
        data = StoreSerializer(self.store).data
        self.assertEqual(data['public_url'], 'https://beta.example.com/s/hongdae-store')

    @override_settings(QR_REDIRECT_BASE_URL='https://api.example.com')
    def test_qr_redirect_url_uses_dynamic_token(self):
        data = StoreSerializer(self.store).data
        qr = StoreQRCode.objects.get(store=self.store)
        self.assertEqual(data['qr_redirect_url'], f'https://api.example.com/q/{qr.token}/')

    @override_settings(QR_REDIRECT_BASE_URL='https://api.example.com/')
    def test_qr_redirect_url_strips_trailing_slash(self):
        data = StoreSerializer(self.store).data
        qr = StoreQRCode.objects.get(store=self.store)
        self.assertEqual(data['qr_redirect_url'], f'https://api.example.com/q/{qr.token}/')

    @override_settings(QR_REDIRECT_BASE_URL='https://api.example.com')
    def test_qr_url_encodes_dynamic_redirect_url(self):
        data = StoreSerializer(self.store).data
        qr = StoreQRCode.objects.get(store=self.store)
        self.assertTrue(data['qr_url'].startswith(
            'https://api.qrserver.com/v1/create-qr-code/?',
        ))
        self.assertIn('size=200x200', data['qr_url'])
        self.assertIn(
            f'data=https%3A%2F%2Fapi.example.com%2Fq%2F{qr.token}%2F',
            data['qr_url'],
        )

    def test_qr_scan_metrics_are_included(self):
        data = StoreSerializer(self.store).data
        self.assertEqual(data['qr_scan_count'], 0)
        self.assertIsNone(data['qr_last_scanned_at'])


class StoreQRCodeRedirectAPITests(APITestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = Store.objects.create(
            owner=self.owner,
            name='홍대',
            slug='hongdae-store',
        )
        self.qr = StoreQRCode.objects.create(store=self.store)

    def _url(self, token=None):
        return reverse('store-qr-redirect', args=[token or self.qr.token])

    @override_settings(PUBLIC_BASE_URL='https://beta.example.com')
    def test_redirect_records_scan(self):
        res = self.client.get(
            self._url(),
            HTTP_USER_AGENT='scan-agent',
            REMOTE_ADDR='203.0.113.10',
        )
        self.assertEqual(res.status_code, 302)
        self.assertEqual(res['Location'], 'https://beta.example.com/s/hongdae-store')

        self.qr.refresh_from_db()
        self.assertEqual(self.qr.scan_count, 1)
        self.assertIsNotNone(self.qr.last_scanned_at)

        scan = StoreQRCodeScan.objects.get(qr=self.qr)
        self.assertEqual(scan.user_agent, 'scan-agent')
        self.assertTrue(scan.ip_hash)
        self.assertNotEqual(scan.ip_hash, '203.0.113.10')

    def test_inactive_qr_returns_404_without_scan(self):
        self.qr.is_active = False
        self.qr.save(update_fields=['is_active'])
        res = self.client.get(self._url())
        self.assertEqual(res.status_code, 404)
        self.assertEqual(StoreQRCodeScan.objects.count(), 0)

    def test_inactive_store_returns_404_without_scan(self):
        self.store.is_active = False
        self.store.save(update_fields=['is_active'])
        res = self.client.get(self._url())
        self.assertEqual(res.status_code, 404)
        self.assertEqual(StoreQRCodeScan.objects.count(), 0)

    def test_unknown_token_returns_404(self):
        res = self.client.get(self._url('00000000-0000-0000-0000-000000000000'))
        self.assertEqual(res.status_code, 404)


# ─────────────────────────────────────────────────
# GET /api/v1/public/places/{slug}
# ─────────────────────────────────────────────────


class PublicPlaceDetailAPITests(APITestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = Store.objects.create(
            owner=self.owner,
            name='홍대 거리',
            slug='hongdae-street',
            center_lat=37.5563,
            center_lng=126.9234,
            bbox_min_lat=37.5550,
            bbox_max_lat=37.5575,
            bbox_min_lng=126.9220,
            bbox_max_lng=126.9250,
        )

    def _url(self, slug):
        return reverse('public-place-detail', args=[slug])

    def test_returns_full_place_meta(self):
        res = self.client.get(self._url('hongdae-street'))
        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        data = res.json()

        # uuid는 문자열
        self.assertEqual(data['place_id'], str(self.store.uuid))
        self.assertEqual(data['slug'], 'hongdae-street')
        self.assertEqual(data['name'], '홍대 거리')
        self.assertEqual(data['status'], 'ACTIVE')

        # center / bbox / grid 모두 채워짐
        self.assertEqual(data['center'], {'lat': 37.5563, 'lng': 126.9234})
        self.assertEqual(data['bbox']['min_lat'], 37.5550)
        self.assertEqual(data['bbox']['max_lat'], 37.5575)
        self.assertEqual(data['grid']['cell_size_m'], 10)
        self.assertEqual(data['grid']['origin_lat'], 37.5550)  # bbox.min 자동
        self.assertIsNotNone(data['grid']['m_per_deg_lat'])

    def test_inactive_returns_404(self):
        Store.objects.filter(slug='hongdae-street').update(is_active=False)
        res = self.client.get(self._url('hongdae-street'))
        self.assertEqual(res.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_unknown_slug_returns_404(self):
        res = self.client.get(self._url('does-not-exist'))
        self.assertEqual(res.status_code, http_status.HTTP_404_NOT_FOUND)

    def test_no_grid_meta_returns_nulls(self):
        Store.objects.create(
            owner=self.owner, name='No Grid', slug='no-grid',
        )
        res = self.client.get(self._url('no-grid'))
        self.assertEqual(res.status_code, http_status.HTTP_200_OK)
        data = res.json()
        self.assertIsNone(data['center'])
        self.assertIsNone(data['bbox'])
        self.assertIsNone(data['grid'])
        self.assertIsNone(data['marker'])

    def test_response_keys_match_contract(self):
        res = self.client.get(self._url('hongdae-street'))
        data = res.json()
        self.assertEqual(
            set(data.keys()),
            {'place_id', 'slug', 'name', 'status', 'center', 'bbox', 'grid', 'marker'},
        )


# ─────────────────────────────────────────────────
# GET /api/v1/owner/stores
# ─────────────────────────────────────────────────


class OwnerStoreListAPITests(APITestCase):
    URL = reverse('owner-store-list')

    def setUp(self):
        self.owner_a = make_owner(email='a@example.com')
        self.owner_b = make_owner(email='b@example.com')
        self.store_a = Store.objects.create(
            owner=self.owner_a, name='A 매장', slug='a-store',
        )
        self.store_b = Store.objects.create(
            owner=self.owner_b, name='B 매장', slug='b-store',
        )

    def _auth_as(self, user):
        login = self.client.post(reverse('owner-auth-login'), {
            'email': user.email, 'password': 'pw',
        }, format='json').json()
        return f'Bearer {login["access"]}'

    def test_returns_only_my_stores(self):
        res = self.client.get(
            self.URL,
            HTTP_AUTHORIZATION=self._auth_as(self.owner_a),
        )
        self.assertEqual(res.status_code, 200)
        slugs = [s['slug'] for s in res.json()]
        self.assertEqual(slugs, ['a-store'])

    def test_no_token_returns_401(self):
        res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 401)

    def test_response_includes_pending_count(self):
        # owner_a 매장에 pending/approved 메모 추가
        from records.models import Record
        Record.objects.create(
            store=self.store_a, content='pending', latitude=None, longitude=None,
        )
        # status를 강제로 pending으로 (require_approval=True 기본값이므로 자동 pending)
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self._auth_as(self.owner_a))
        data = res.json()[0]
        self.assertEqual(data['pending_count'], 1)

    def test_response_keys(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self._auth_as(self.owner_a))
        item = res.json()[0]
        self.assertEqual(
            set(item.keys()),
            {'place_id', 'slug', 'name', 'is_active',
             'theme', 'require_approval', 'pending_count', 'created_at'},
        )
