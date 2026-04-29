"""
stores.tests
────────────
Store 모델 grid 자동 채움 + 공개 API 테스트.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

from stores.models import Store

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

    def test_response_keys_match_contract(self):
        res = self.client.get(self._url('hongdae-street'))
        data = res.json()
        self.assertEqual(
            set(data.keys()),
            {'place_id', 'slug', 'name', 'status', 'center', 'bbox', 'grid'},
        )
