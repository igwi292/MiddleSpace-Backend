"""
records.tests
─────────────
Record 모델 grid 자동 산출 + sticker_type + RecordImage + 공개 API 테스트.
"""

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from rest_framework import status as http_status
from rest_framework.test import APITestCase

from records.models import Record, RecordImage
from stores.models import Store

User = get_user_model()


def make_owner(email='owner@example.com'):
    return User.objects.create_user(
        email=email, password='pw', user_type=User.UserType.OWNER,
    )


def make_store_with_grid(owner, slug='hongdae-1', require_approval=False):
    return Store.objects.create(
        owner=owner,
        name='홍대',
        slug=slug,
        center_lat=37.555,
        center_lng=126.922,
        bbox_min_lat=37.5550,
        bbox_max_lat=37.5575,
        bbox_min_lng=126.9220,
        bbox_max_lng=126.9250,
        m_per_deg_lat=111320.0,
        m_per_deg_lng=88370.5,
        require_approval=require_approval,
    )


def make_store_without_grid(owner, slug='nogrid-1'):
    return Store.objects.create(
        owner=owner, name='그리드 없는 매장', slug=slug,
    )


class RecordGridAutoComputeTests(TestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(self.owner)

    def test_lat_lng_triggers_grid_calc(self):
        record = Record.objects.create(
            store=self.store,
            content='hi',
            latitude=37.5560,
            longitude=126.9230,
        )
        # 0.001° lat × 111320 = 111.32m → cell_y = 11
        # 0.001° lng × 88370.5 = 88.37m → cell_x = 8
        self.assertEqual(record.grid_x, 8)
        self.assertEqual(record.grid_y, 11)

    def test_no_lat_lng_no_grid(self):
        record = Record.objects.create(store=self.store, content='hi')
        self.assertIsNone(record.grid_x)
        self.assertIsNone(record.grid_y)

    def test_explicit_grid_xy_preserved(self):
        record = Record.objects.create(
            store=self.store,
            content='hi',
            latitude=37.5560,
            longitude=126.9230,
            grid_x=99,
            grid_y=99,
        )
        self.assertEqual(record.grid_x, 99)
        self.assertEqual(record.grid_y, 99)

    def test_store_without_grid_skips_compute(self):
        store = make_store_without_grid(self.owner)
        record = Record.objects.create(
            store=store,
            content='hi',
            latitude=37.5560,
            longitude=126.9230,
        )
        self.assertIsNone(record.grid_x)
        self.assertIsNone(record.grid_y)


class RecordRequireApprovalTests(TestCase):
    """기존 require_approval 분기 로직이 새 save() 변경 후에도 그대로 동작하는지."""

    def setUp(self):
        self.owner = make_owner()

    def test_require_approval_true_pending(self):
        store = make_store_with_grid(self.owner, require_approval=True)
        record = Record.objects.create(store=store, content='hi')
        self.assertEqual(record.status, Record.Status.PENDING)

    def test_require_approval_false_approved(self):
        store = make_store_with_grid(self.owner, require_approval=False)
        record = Record.objects.create(store=store, content='hi')
        self.assertEqual(record.status, Record.Status.APPROVED)


class RecordStickerTypeTests(TestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(self.owner)

    def test_default_none(self):
        record = Record.objects.create(store=self.store, content='hi')
        self.assertEqual(record.sticker_type, Record.StickerType.NONE)

    def test_heart(self):
        record = Record.objects.create(
            store=self.store, content='hi', sticker_type=Record.StickerType.HEART,
        )
        self.assertEqual(record.sticker_type, 'HEART')


class RecordImageTests(TestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(self.owner)
        self.record = Record.objects.create(store=self.store, content='hi')

    def test_object_key_autofill_from_image_name(self):
        # ImageField는 실제 파일 없이도 name만 세팅 가능
        img = RecordImage(record=self.record)
        img.image.name = 'records/images/2026/04/test.jpg'
        img.save()
        self.assertEqual(img.object_key, 'records/images/2026/04/test.jpg')

    def test_explicit_object_key_preserved(self):
        img = RecordImage(record=self.record, object_key='custom/key.jpg')
        img.image.name = 'records/images/2026/04/test.jpg'
        img.save()
        self.assertEqual(img.object_key, 'custom/key.jpg')

    def test_record_images_related(self):
        img1 = RecordImage(record=self.record, sort_order=1)
        img1.image.name = 'a.jpg'
        img1.save()
        img2 = RecordImage(record=self.record, sort_order=0)
        img2.image.name = 'b.jpg'
        img2.save()
        # sort_order asc → b가 먼저
        self.assertEqual(list(self.record.images.all()), [img2, img1])


# ─────────────────────────────────────────────────
# GET /api/v1/public/places/{slug}/memories
# ─────────────────────────────────────────────────


class PublicMemoryListAPITests(APITestCase):
    SLUG = 'hongdae-street'

    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(self.owner, slug=self.SLUG, require_approval=False)

    def _create_memory(self, lat, lng, content='hi', sticker='NONE'):
        return Record.objects.create(
            store=self.store,
            content=content,
            latitude=lat,
            longitude=lng,
            sticker_type=sticker,
        )

    def _url(self, slug=None):
        return reverse('public-memory-list', args=[slug or self.SLUG])

    # ── 모드 A: cells ────────────────────────────────────────

    def test_cells_mode_returns_only_matching_cells(self):
        m1 = self._create_memory(37.5562, 126.9230)
        m2 = self._create_memory(37.5570, 126.9245)
        # m1만 매칭하는 셀
        res = self.client.get(self._url(), {'cells': f'{m1.grid_x}_{m1.grid_y}'})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['items'][0]['id'], str(m1.uuid))

    def test_cells_mode_too_many_returns_400(self):
        cells = ','.join(f'{i}_0' for i in range(60))
        res = self.client.get(self._url(), {'cells': cells})
        self.assertEqual(res.status_code, 400)

    def test_cells_mode_empty_returns_empty(self):
        res = self.client.get(self._url(), {'cells': ''})
        self.assertEqual(res.json()['items'], [])

    # ── 모드 B: radius ───────────────────────────────────────

    def test_radius_mode_returns_nearby(self):
        m = self._create_memory(37.5562, 126.9230)
        res = self.client.get(self._url(), {
            'lat': '37.5562', 'lng': '126.9230', 'radius_m': '30',
        })
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(len(data['items']), 1)
        self.assertEqual(data['items'][0]['id'], str(m.uuid))

    def test_radius_mode_too_large_returns_400(self):
        res = self.client.get(self._url(), {
            'lat': '37.5562', 'lng': '126.9230', 'radius_m': '500',
        })
        self.assertEqual(res.status_code, 400)

    def test_radius_mode_non_numeric_returns_400(self):
        res = self.client.get(self._url(), {
            'lat': 'not-a-number', 'lng': '126.9230', 'radius_m': '30',
        })
        self.assertEqual(res.status_code, 400)

    # ── 가시성 필터 ─────────────────────────────────────────

    def test_pending_excluded(self):
        m = self._create_memory(37.5562, 126.9230)
        m.status = Record.Status.PENDING
        m.save()
        res = self.client.get(self._url())
        self.assertEqual(res.json()['items'], [])

    def test_soft_deleted_excluded(self):
        m = self._create_memory(37.5562, 126.9230)
        m.is_deleted = True
        m.save()
        res = self.client.get(self._url())
        self.assertEqual(res.json()['items'], [])

    def test_non_gps_records_excluded(self):
        # latitude/longitude 없이 생성 → grid_x/y NULL → 제외
        Record.objects.create(store=self.store, content='no gps')
        res = self.client.get(self._url())
        self.assertEqual(res.json()['items'], [])

    # ── 매장 / 라우팅 ───────────────────────────────────────

    def test_inactive_store_returns_404(self):
        Store.objects.filter(slug=self.SLUG).update(is_active=False)
        res = self.client.get(self._url())
        self.assertEqual(res.status_code, 404)

    def test_unknown_slug_returns_404(self):
        res = self.client.get(self._url('does-not-exist'))
        self.assertEqual(res.status_code, 404)

    # ── 응답 형태 ───────────────────────────────────────────

    def test_response_shape_matches_contract(self):
        m = self._create_memory(37.5562, 126.9230, content='hello', sticker='HEART')
        res = self.client.get(self._url())
        item = res.json()['items'][0]
        self.assertEqual(
            set(item.keys()),
            {'id', 'grid_cell', 'point', 'author_nickname', 'content',
             'sticker_type', 'images', 'created_at'},
        )
        self.assertEqual(set(item['grid_cell'].keys()), {'grid_x', 'grid_y'})
        self.assertEqual(set(item['point'].keys()), {'lat', 'lng'})
        self.assertEqual(item['sticker_type'], 'HEART')
        self.assertEqual(item['id'], str(m.uuid))
        self.assertEqual(item['content'], 'hello')

    def test_orders_by_created_at_desc(self):
        m1 = self._create_memory(37.5562, 126.9230, content='first')
        m2 = self._create_memory(37.5562, 126.9230, content='second')
        res = self.client.get(self._url())
        items = res.json()['items']
        # 가장 최근 생성된 것이 먼저 나옴
        self.assertEqual(items[0]['id'], str(m2.uuid))
        self.assertEqual(items[1]['id'], str(m1.uuid))


# ─────────────────────────────────────────────────
# POST /api/v1/public/places/{slug}/memories
# ─────────────────────────────────────────────────


class PublicMemoryCreateAPITests(APITestCase):
    SLUG = 'hongdae-street'

    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(self.owner, slug=self.SLUG, require_approval=False)

    def _url(self):
        return reverse('public-memory-list', args=[self.SLUG])

    def _payload(self, **overrides):
        base = {
            'lat': 37.5562,
            'lng': 126.9230,
            'author_nickname': '지나가던 손님',
            'content': '오늘 여기서 친구랑 떡볶이 먹었다.',
            'sticker_type': 'HEART',
        }
        base.update(overrides)
        return base

    # ── 정상 흐름 ───────────────────────────────────────────

    def test_creates_memory(self):
        res = self.client.post(self._url(), self._payload(), format='json')
        self.assertEqual(res.status_code, http_status.HTTP_201_CREATED)
        data = res.json()
        self.assertEqual(data['author_nickname'], '지나가던 손님')
        self.assertEqual(data['content'], '오늘 여기서 친구랑 떡볶이 먹었다.')
        self.assertEqual(data['sticker_type'], 'HEART')
        self.assertEqual(data['point'], {'lat': 37.5562, 'lng': 126.9230})
        # 셀이 자동 계산됨
        self.assertIsNotNone(data['grid_cell']['grid_x'])
        self.assertIsNotNone(data['grid_cell']['grid_y'])
        # DB 검증
        record = Record.objects.get(uuid=data['id'])
        self.assertEqual(record.latitude, 37.5562)
        self.assertEqual(record.author, None)  # 익명

    def test_default_sticker_is_none(self):
        payload = self._payload()
        del payload['sticker_type']
        res = self.client.post(self._url(), payload, format='json')
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.json()['sticker_type'], 'NONE')

    def test_response_shape_matches_get(self):
        res = self.client.post(self._url(), self._payload(), format='json')
        item = res.json()
        self.assertEqual(
            set(item.keys()),
            {'id', 'grid_cell', 'point', 'author_nickname', 'content',
             'sticker_type', 'images', 'created_at'},
        )

    def test_image_keys_create_record_images(self):
        payload = self._payload(image_keys=[
            'records/images/2026/04/uuid-a.jpg',
            'records/images/2026/04/uuid-b.jpg',
        ])
        res = self.client.post(self._url(), payload, format='json')
        self.assertEqual(res.status_code, 201)
        record = Record.objects.get(uuid=res.json()['id'])
        self.assertEqual(record.images.count(), 2)
        keys = sorted(img.object_key for img in record.images.all())
        self.assertEqual(keys, [
            'records/images/2026/04/uuid-a.jpg',
            'records/images/2026/04/uuid-b.jpg',
        ])

    def test_require_approval_sets_pending(self):
        Store.objects.filter(slug=self.SLUG).update(require_approval=True)
        res = self.client.post(self._url(), self._payload(), format='json')
        self.assertEqual(res.status_code, 201)
        record = Record.objects.get(uuid=res.json()['id'])
        self.assertEqual(record.status, Record.Status.PENDING)

    # ── 검증 실패 ───────────────────────────────────────────

    def test_bbox_outside_returns_400(self):
        # 매장 bbox: 37.5550~37.5575, 126.9220~126.9250
        res = self.client.post(self._url(), self._payload(
            lat=35.0, lng=130.0,
        ), format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('lat', res.json())

    def test_invalid_sticker_returns_400(self):
        res = self.client.post(self._url(), self._payload(
            sticker_type='INVALID',
        ), format='json')
        self.assertEqual(res.status_code, 400)

    def test_content_too_long_returns_400(self):
        res = self.client.post(self._url(), self._payload(
            content='x' * 501,
        ), format='json')
        self.assertEqual(res.status_code, 400)

    def test_missing_required_returns_400(self):
        res = self.client.post(self._url(), {}, format='json')
        self.assertEqual(res.status_code, 400)
        body = res.json()
        # 4개 필드 누락 — 모두 에러로 잡혀야 함
        for field in ('lat', 'lng', 'author_nickname', 'content'):
            self.assertIn(field, body)

    def test_too_many_images_returns_400(self):
        res = self.client.post(self._url(), self._payload(
            image_keys=[f'k-{i}.jpg' for i in range(11)],
        ), format='json')
        self.assertEqual(res.status_code, 400)

    # ── 라우팅 ─────────────────────────────────────────────

    def test_inactive_store_returns_404(self):
        Store.objects.filter(slug=self.SLUG).update(is_active=False)
        res = self.client.post(self._url(), self._payload(), format='json')
        self.assertEqual(res.status_code, 404)

    def test_unknown_slug_returns_404(self):
        url = reverse('public-memory-list', args=['nope'])
        res = self.client.post(url, self._payload(), format='json')
        self.assertEqual(res.status_code, 404)
