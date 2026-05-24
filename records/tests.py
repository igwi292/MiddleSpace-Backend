"""
records.tests
─────────────
Record 모델 grid 자동 산출 + sticker_type + RecordImage + 공개 API 테스트.
"""

import tempfile
from io import BytesIO

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from PIL import Image
from rest_framework import status as http_status
from rest_framework.test import APITestCase
from rest_framework_simplejwt.tokens import RefreshToken

from records.models import Record, RecordImage, RecordReport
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
            {'id', 'grid_cell', 'point', 'anchor', 'author_nickname', 'content',
             'status', 'sticker_type', 'images', 'created_at'},
        )
        self.assertEqual(set(item['grid_cell'].keys()), {'grid_x', 'grid_y'})
        self.assertEqual(set(item['point'].keys()), {'lat', 'lng'})
        self.assertIsNone(item['anchor'])
        self.assertEqual(item['status'], 'approved')
        self.assertEqual(item['sticker_type'], 'HEART')
        self.assertEqual(item['id'], str(m.uuid))
        self.assertEqual(item['content'], 'hello')

    def test_orders_by_created_at_desc(self):
        from datetime import timedelta
        from django.utils import timezone
        m1 = self._create_memory(37.5562, 126.9230, content='first')
        m2 = self._create_memory(37.5562, 126.9230, content='second')
        # SQLite는 초 단위 정밀도만 보장하므로 명시적으로 1초 차이를 부여한다.
        Record.objects.filter(pk=m1.pk).update(created_at=timezone.now() - timedelta(seconds=1))
        Record.objects.filter(pk=m2.pk).update(created_at=timezone.now())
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
        self.assertEqual(data['status'], 'approved')
        self.assertEqual(data['sticker_type'], 'HEART')
        self.assertEqual(data['point'], {'lat': 37.5562, 'lng': 126.9230})
        self.assertIsNone(data['anchor'])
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
            {'id', 'grid_cell', 'point', 'anchor', 'author_nickname', 'content',
             'status', 'sticker_type', 'images', 'created_at'},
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
        self.assertEqual(res.json()['status'], 'pending')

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
        # 필수 텍스트 필드 누락 — 좌표는 GPS 또는 AR anchor 중 하나면 됨.
        for field in ('author_nickname', 'content'):
            self.assertIn(field, body)

    def test_missing_coordinates_returns_400(self):
        payload = self._payload()
        del payload['lat']
        del payload['lng']
        res = self.client.post(self._url(), payload, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('non_field_errors', res.json())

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


# ─────────────────────────────────────────────────
# POST /api/v1/public/memories/{uuid}/reports
# ─────────────────────────────────────────────────


class PublicMemoryReportAPITests(APITestCase):
    def setUp(self):
        self.owner = make_owner()
        self.store = make_store_with_grid(
            self.owner, slug='report-store', require_approval=False,
        )
        self.memory = Record.objects.create(
            store=self.store,
            content='신고 대상',
            latitude=37.5562,
            longitude=126.9230,
        )

    def _url(self, memory=None):
        return reverse('public-memory-report', args=[memory or self.memory.uuid])

    def test_creates_report_for_visible_memory(self):
        res = self.client.post(
            self._url(),
            {'reason': '부적절한 내용'},
            format='json',
        )
        self.assertEqual(res.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(res.json(), {'ok': True})
        report = RecordReport.objects.get(record=self.memory)
        self.assertEqual(report.reason, '부적절한 내용')

    def test_reason_is_optional(self):
        res = self.client.post(self._url(), {}, format='json')
        self.assertEqual(res.status_code, http_status.HTTP_201_CREATED)
        self.assertEqual(RecordReport.objects.get(record=self.memory).reason, '')

    def test_pending_memory_returns_404(self):
        self.memory.status = Record.Status.PENDING
        self.memory.save(update_fields=['status', 'updated_at'])
        res = self.client.post(self._url(), {'reason': 'x'}, format='json')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(RecordReport.objects.count(), 0)

    def test_inactive_store_returns_404(self):
        Store.objects.filter(pk=self.store.pk).update(is_active=False)
        res = self.client.post(self._url(), {'reason': 'x'}, format='json')
        self.assertEqual(res.status_code, 404)
        self.assertEqual(RecordReport.objects.count(), 0)

    def test_unknown_memory_returns_404(self):
        res = self.client.post(
            reverse('public-memory-report', args=['00000000-0000-0000-0000-000000000000']),
            {'reason': 'x'},
            format='json',
        )
        self.assertEqual(res.status_code, 404)

    def test_reason_too_long_returns_400(self):
        res = self.client.post(self._url(), {'reason': 'x' * 201}, format='json')
        self.assertEqual(res.status_code, 400)
        self.assertIn('reason', res.json())


# ─────────────────────────────────────────────────
# POST /api/v1/public/uploads
# ─────────────────────────────────────────────────


def make_test_image(
    *, size: tuple[int, int] = (100, 80), fmt: str = 'JPEG', name: str | None = None,
) -> SimpleUploadedFile:
    """Pillow로 임의 이미지 생성 → multipart 업로드용 SimpleUploadedFile."""
    bio = BytesIO()
    Image.new('RGB', size, color=(200, 100, 50)).save(bio, format=fmt)
    bio.seek(0)
    ext_map = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp'}
    ext = ext_map.get(fmt, fmt.lower())
    filename = name or f'test.{ext}'
    return SimpleUploadedFile(filename, bio.read(), content_type=f'image/{ext}')


@override_settings(MEDIA_ROOT=tempfile.mkdtemp())
class PublicUploadAPITests(APITestCase):
    URL = '/api/v1/public/uploads'

    # ── 정상 흐름 ───────────────────────────────────────────

    def test_jpeg_upload(self):
        file = make_test_image(size=(120, 80), fmt='JPEG')
        res = self.client.post(self.URL, {'file': file}, format='multipart')
        self.assertEqual(res.status_code, http_status.HTTP_201_CREATED)
        data = res.json()
        self.assertEqual(set(data.keys()), {'object_key', 'url', 'width', 'height'})
        self.assertTrue(data['object_key'].startswith('uploads/'))
        self.assertTrue(data['object_key'].endswith('.jpg'))
        self.assertTrue(data['url'].endswith(data['object_key']))
        self.assertEqual(data['width'], 120)
        self.assertEqual(data['height'], 80)

    def test_png_upload(self):
        file = make_test_image(size=(64, 64), fmt='PNG')
        res = self.client.post(self.URL, {'file': file}, format='multipart')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.json()['object_key'].endswith('.png'))

    def test_webp_upload(self):
        file = make_test_image(size=(50, 30), fmt='WEBP')
        res = self.client.post(self.URL, {'file': file}, format='multipart')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.json()['object_key'].endswith('.webp'))

    def test_object_key_can_be_used_in_memory_create(self):
        """업로드 후 받은 object_key를 메모 작성 image_keys에 넣으면 RecordImage 생성됨."""
        owner = make_owner()
        store = make_store_with_grid(owner, slug='upload-test', require_approval=False)

        upload_res = self.client.post(
            self.URL,
            {'file': make_test_image()},
            format='multipart',
        )
        key = upload_res.json()['object_key']

        memory_url = reverse('public-memory-list', args=['upload-test'])
        memory_res = self.client.post(memory_url, {
            'lat': 37.5562, 'lng': 126.9230,
            'author_nickname': 'tester',
            'content': 'with image',
            'image_keys': [key],
        }, format='json')
        self.assertEqual(memory_res.status_code, 201)

        record = Record.objects.get(uuid=memory_res.json()['id'])
        self.assertEqual(record.images.count(), 1)
        self.assertEqual(record.images.first().object_key, key)

    # ── 검증 실패 ───────────────────────────────────────────

    def test_missing_file_returns_400(self):
        res = self.client.post(self.URL, {}, format='multipart')
        self.assertEqual(res.status_code, 400)
        self.assertIn('file', res.json())

    def test_unsupported_extension_returns_400(self):
        # 확장자만 .gif인 (실제 GIF) 파일
        bio = BytesIO()
        Image.new('RGB', (10, 10)).save(bio, format='GIF')
        bio.seek(0)
        file = SimpleUploadedFile('test.gif', bio.read(), content_type='image/gif')
        res = self.client.post(self.URL, {'file': file}, format='multipart')
        self.assertEqual(res.status_code, 400)

    def test_non_image_returns_400(self):
        file = SimpleUploadedFile('hax.jpg', b'this is not an image', content_type='image/jpeg')
        res = self.client.post(self.URL, {'file': file}, format='multipart')
        # ImageField가 Pillow 검증 실패로 400
        self.assertEqual(res.status_code, 400)


# ─────────────────────────────────────────────────
# Owner 메모 관리 — list / approve / reject / hide / delete
# ─────────────────────────────────────────────────


def auth_header_for(client, user, password='pw'):
    return f'Bearer {str(RefreshToken.for_user(user).access_token)}'


class OwnerStoreMemoryListAPITests(APITestCase):
    SLUG = 'list-store'

    def setUp(self):
        self.owner = make_owner(email='owner1@example.com')
        self.other_owner = make_owner(email='owner2@example.com')
        self.store = make_store_with_grid(self.owner, slug=self.SLUG, require_approval=True)
        # 다양한 상태의 메모 4건
        self.m_pending = Record.objects.create(
            store=self.store, content='p', latitude=37.5562, longitude=126.9230,
        )
        self.m_approved = Record.objects.create(
            store=self.store, content='a', latitude=37.5562, longitude=126.9231,
        )
        self.m_approved.status = 'approved'
        self.m_approved.save()
        self.m_rejected = Record.objects.create(
            store=self.store, content='r', latitude=37.5562, longitude=126.9232,
        )
        self.m_rejected.status = 'rejected'
        self.m_rejected.save()

    def _url(self, slug=None):
        return reverse('owner-store-memory-list', args=[slug or self.SLUG])

    def test_returns_all_statuses(self):
        res = self.client.get(
            self._url(), HTTP_AUTHORIZATION=auth_header_for(self.client, self.owner),
        )
        self.assertEqual(res.status_code, 200)
        statuses = sorted(item['status'] for item in res.json()['items'])
        self.assertEqual(statuses, ['APPROVED', 'PENDING', 'REJECTED'])

    def test_status_filter_pending(self):
        res = self.client.get(
            self._url() + '?status=PENDING',
            HTTP_AUTHORIZATION=auth_header_for(self.client, self.owner),
        )
        items = res.json()['items']
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]['status'], 'PENDING')

    def test_other_owner_gets_404(self):
        res = self.client.get(
            self._url(),
            HTTP_AUTHORIZATION=auth_header_for(self.client, self.other_owner),
        )
        self.assertEqual(res.status_code, 404)

    def test_no_auth_returns_401(self):
        res = self.client.get(self._url())
        self.assertEqual(res.status_code, 401)

    def test_response_includes_owner_only_fields(self):
        res = self.client.get(
            self._url(), HTTP_AUTHORIZATION=auth_header_for(self.client, self.owner),
        )
        item = res.json()['items'][0]
        # public 필드 + status / report_count / is_deleted / updated_at 추가
        self.assertIn('status', item)
        self.assertIn('report_count', item)
        self.assertIn('is_deleted', item)
        self.assertIn('updated_at', item)

    def test_response_includes_report_count(self):
        RecordReport.objects.create(record=self.m_pending, reason='one')
        RecordReport.objects.create(record=self.m_pending, reason='two')
        res = self.client.get(
            self._url() + '?status=PENDING',
            HTTP_AUTHORIZATION=auth_header_for(self.client, self.owner),
        )
        item = res.json()['items'][0]
        self.assertEqual(item['id'], str(self.m_pending.uuid))
        self.assertEqual(item['report_count'], 2)


class OwnerMemoryActionTests(APITestCase):
    def setUp(self):
        self.owner = make_owner(email='action@example.com')
        self.other = make_owner(email='other@example.com')
        self.store = make_store_with_grid(self.owner, slug='act-store', require_approval=True)
        self.memory = Record.objects.create(
            store=self.store, content='hello',
            latitude=37.5562, longitude=126.9230,
        )
        self.auth = auth_header_for(self.client, self.owner)
        self.other_auth = auth_header_for(self.client, self.other)

    def _act(self, action: str, uuid=None, auth=None):
        url = reverse(f'owner-memory-{action}', args=[uuid or self.memory.uuid])
        return self.client.post(url, {}, HTTP_AUTHORIZATION=auth or self.auth)

    # ── approve / reject / hide ───────────────────────────

    def test_approve_changes_status(self):
        res = self._act('approve')
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'APPROVED')
        self.memory.refresh_from_db()
        self.assertEqual(self.memory.status, 'approved')

    def test_reject_changes_status(self):
        res = self._act('reject')
        self.assertEqual(res.json()['status'], 'REJECTED')

    def test_hide_changes_status(self):
        res = self._act('hide')
        self.assertEqual(res.json()['status'], 'HIDDEN')

    def test_action_on_other_owners_memory_returns_404(self):
        res = self._act('approve', auth=self.other_auth)
        self.assertEqual(res.status_code, 404)
        # 상태 변경 안 됨 검증
        self.memory.refresh_from_db()
        self.assertEqual(self.memory.status, 'pending')

    def test_action_without_auth_returns_401(self):
        url = reverse('owner-memory-approve', args=[self.memory.uuid])
        res = self.client.post(url, {})
        self.assertEqual(res.status_code, 401)

    # ── soft delete ───────────────────────────────────────

    def test_delete_soft_marks(self):
        url = reverse('owner-memory-delete', args=[self.memory.uuid])
        res = self.client.delete(url, HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 204)
        # all_objects로 확인 (objects는 is_deleted=False만)
        memory = Record.all_objects.get(pk=self.memory.pk)
        self.assertTrue(memory.is_deleted)
        self.assertIsNotNone(memory.deleted_at)

    def test_delete_other_owners_memory_returns_404(self):
        url = reverse('owner-memory-delete', args=[self.memory.uuid])
        res = self.client.delete(url, HTTP_AUTHORIZATION=self.other_auth)
        self.assertEqual(res.status_code, 404)
        self.memory.refresh_from_db()
        self.assertFalse(self.memory.is_deleted)

    def test_already_deleted_returns_404(self):
        self.memory.is_deleted = True
        self.memory.save()
        res = self._act('approve')
        self.assertEqual(res.status_code, 404)


# ─────────────────────────────────────────────────
# 액션 시 신고 자동 처리 정책
# ─────────────────────────────────────────────────


class OwnerMemoryActionReportResolutionTests(APITestCase):
    """approve/reject → dismissed, hide/delete → resolved."""

    def setUp(self):
        self.owner = make_owner(email='report-res@example.com')
        self.store = make_store_with_grid(self.owner, slug='rep-store', require_approval=True)
        self.memory = Record.objects.create(
            store=self.store, content='신고 있는 메모',
            latitude=37.5562, longitude=126.9230,
        )
        self.auth = auth_header_for(self.client, self.owner)
        # pending 신고 2건 생성
        self.r1 = RecordReport.objects.create(record=self.memory, reason='신고1')
        self.r2 = RecordReport.objects.create(record=self.memory, reason='신고2')

    def _act(self, action: str):
        url = reverse(f'owner-memory-{action}', args=[self.memory.uuid])
        if action == 'delete':
            return self.client.delete(url, HTTP_AUTHORIZATION=self.auth)
        return self.client.post(url, {}, HTTP_AUTHORIZATION=self.auth)

    def _refresh_reports(self):
        self.r1.refresh_from_db()
        self.r2.refresh_from_db()

    def test_approve_dismisses_pending_reports(self):
        self._act('approve')
        self._refresh_reports()
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.DISMISSED)
        self.assertEqual(self.r2.status, RecordReport.ReportStatus.DISMISSED)

    def test_reject_dismisses_pending_reports(self):
        self._act('reject')
        self._refresh_reports()
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.DISMISSED)
        self.assertEqual(self.r2.status, RecordReport.ReportStatus.DISMISSED)

    def test_hide_resolves_pending_reports(self):
        self._act('hide')
        self._refresh_reports()
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.RESOLVED)
        self.assertEqual(self.r2.status, RecordReport.ReportStatus.RESOLVED)

    def test_delete_resolves_pending_reports(self):
        self._act('delete')
        self._refresh_reports()
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.RESOLVED)
        self.assertEqual(self.r2.status, RecordReport.ReportStatus.RESOLVED)

    def test_already_resolved_report_not_changed_by_approve(self):
        self.r1.status = RecordReport.ReportStatus.RESOLVED
        self.r1.save(update_fields=['status'])
        self._act('approve')
        self.r1.refresh_from_db()
        # 이미 처리된 신고는 approve 액션으로 dismissed가 되면 안 됨
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.RESOLVED)

    def test_already_dismissed_report_not_changed_by_hide(self):
        self.r2.status = RecordReport.ReportStatus.DISMISSED
        self.r2.save(update_fields=['status'])
        self._act('hide')
        self.r2.refresh_from_db()
        self.assertEqual(self.r2.status, RecordReport.ReportStatus.DISMISSED)

    def test_action_without_pending_reports_succeeds(self):
        RecordReport.objects.filter(record=self.memory).delete()
        res = self._act('approve')
        self.assertEqual(res.status_code, 200)

    def test_memory_status_and_report_update_are_atomic(self):
        """memory 상태 변경과 신고 처리가 하나의 트랜잭션으로 묶임을 간접 검증."""
        res = self._act('approve')
        self.assertEqual(res.status_code, 200)
        self.memory.refresh_from_db()
        self._refresh_reports()
        # 둘 다 반영되어 있어야 함
        self.assertEqual(self.memory.status, Record.Status.APPROVED)
        self.assertEqual(self.r1.status, RecordReport.ReportStatus.DISMISSED)


# ─────────────────────────────────────────────────
# GET /api/v1/owner/memories/ — 전 매장 통합 조회
# ─────────────────────────────────────────────────


class OwnerMemoryListAPITests(APITestCase):
    URL = reverse('owner-memory-list')

    def setUp(self):
        self.owner = make_owner(email='allm@example.com')
        self.other = make_owner(email='allm-other@example.com')
        self.store1 = make_store_with_grid(self.owner, slug='allm-store1', require_approval=True)
        self.store2 = Store.objects.create(
            owner=self.owner, name='두 번째 매장', slug='allm-store2',
        )
        self.other_store = Store.objects.create(
            owner=self.other, name='타인 매장', slug='allm-other-store',
        )
        self.auth = auth_header_for(self.client, self.owner)
        self.other_auth = auth_header_for(self.client, self.other)

        self.m1 = Record.objects.create(
            store=self.store1, content='매장1 메모',
            latitude=37.5562, longitude=126.9230,
        )
        self.m2 = Record.objects.create(
            store=self.store2, content='매장2 메모',
        )
        self.other_m = Record.objects.create(
            store=self.other_store, content='타인 매장 메모',
        )

    def test_returns_all_own_store_memories(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 200)
        ids = {item['id'] for item in res.json()['items']}
        self.assertIn(str(self.m1.uuid), ids)
        self.assertIn(str(self.m2.uuid), ids)

    def test_does_not_return_other_owner_memories(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.auth)
        ids = {item['id'] for item in res.json()['items']}
        self.assertNotIn(str(self.other_m.uuid), ids)

    def test_status_filter_pending(self):
        # m1, m2 모두 require_approval=True 이므로 pending
        # store2는 require_approval 기본값 True → m2도 pending
        res = self.client.get(
            self.URL + '?status=PENDING',
            HTTP_AUTHORIZATION=self.auth,
        )
        self.assertEqual(res.status_code, 200)
        items = res.json()['items']
        self.assertTrue(all(i['status'] == 'PENDING' for i in items))

    def test_response_shape(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.auth)
        self.assertIn('items', res.json())
        item = res.json()['items'][0]
        self.assertIn('status', item)
        self.assertIn('report_count', item)
        self.assertIn('is_deleted', item)
        self.assertIn('updated_at', item)

    def test_no_auth_returns_401(self):
        res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 401)

    def test_other_owner_sees_own_memories_only(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.other_auth)
        ids = {item['id'] for item in res.json()['items']}
        self.assertIn(str(self.other_m.uuid), ids)
        self.assertNotIn(str(self.m1.uuid), ids)

    def test_report_count_included(self):
        RecordReport.objects.create(record=self.m1, reason='신고')
        res = self.client.get(
            self.URL + '?status=PENDING',
            HTTP_AUTHORIZATION=self.auth,
        )
        items = {i['id']: i for i in res.json()['items']}
        self.assertEqual(items[str(self.m1.uuid)]['report_count'], 1)


class OwnerVisitorPermissionTests(APITestCase):
    """visitor 토큰으로는 owner 엔드포인트 접근 불가.
    visitor는 어떤 login 경로로도 토큰을 받을 수 없으므로 simplejwt로 강제 발급."""

    def setUp(self):
        from rest_framework_simplejwt.tokens import RefreshToken
        self.visitor = User.objects.create_user(
            email='v@example.com', password='pw', user_type=User.UserType.VISITOR,
        )
        refresh = RefreshToken.for_user(self.visitor)
        self.auth = f'Bearer {str(refresh.access_token)}'

    # ── 신규 /api/v1/owner/* 경로 ──────────────────────────────────────────

    def test_owner_store_list_rejects_visitor(self):
        res = self.client.get(reverse('owner-store-list'), HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 403)

    def test_owner_store_memory_list_rejects_visitor(self):
        res = self.client.get(
            reverse('owner-store-memory-list', args=['any-slug']),
            HTTP_AUTHORIZATION=self.auth,
        )
        self.assertEqual(res.status_code, 403)

    def test_owner_memory_list_rejects_visitor(self):
        res = self.client.get(
            reverse('owner-memory-list'),
            HTTP_AUTHORIZATION=self.auth,
        )
        self.assertEqual(res.status_code, 403)

    # ── 레거시 /api/stores/ 경로 ───────────────────────────────────────────

    def test_legacy_stores_list_rejects_visitor(self):
        res = self.client.get('/api/stores/', HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 403)

    # ── 레거시 /api/records/ 경로 ──────────────────────────────────────────

    def test_legacy_records_list_rejects_visitor(self):
        res = self.client.get('/api/records/', HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 403)

    # ── 에러 메시지가 권한 구조를 노출하지 않는지 확인 ─────────────────────

    def test_error_message_does_not_reveal_user_type_requirement(self):
        res = self.client.get(reverse('owner-store-list'), HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 403)
        detail = res.json().get('detail', '')
        self.assertNotIn('owner', detail.lower())


# ─────────────────────────────────────────────────
# GET  /api/v1/owner/reports/
# PATCH /api/v1/owner/reports/{id}/
# ─────────────────────────────────────────────────


class OwnerReportListAPITests(APITestCase):
    URL = reverse('owner-report-list')

    def setUp(self):
        self.owner = make_owner(email='rpt@example.com')
        self.other = make_owner(email='rpt-other@example.com')
        self.store = Store.objects.create(owner=self.owner, name='신고 매장', slug='rpt-store')
        self.other_store = Store.objects.create(owner=self.other, name='타인 매장', slug='rpt-other-store')

        self.memory = Record.objects.create(store=self.store, content='내 메모')
        self.other_memory = Record.objects.create(store=self.other_store, content='타인 메모')

        self.report = RecordReport.objects.create(record=self.memory, reason='욕설')
        self.other_report = RecordReport.objects.create(record=self.other_memory, reason='스팸')

        self.auth = auth_header_for(self.client, self.owner)
        self.other_auth = auth_header_for(self.client, self.other)

    def test_returns_only_own_store_reports(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 200)
        ids = {item['id'] for item in res.json()['items']}
        self.assertIn(self.report.id, ids)
        self.assertNotIn(self.other_report.id, ids)

    def test_status_filter_pending(self):
        RecordReport.objects.create(
            record=self.memory, reason='다른', status=RecordReport.ReportStatus.RESOLVED,
        )
        res = self.client.get(self.URL + '?status=pending', HTTP_AUTHORIZATION=self.auth)
        self.assertEqual(res.status_code, 200)
        statuses = {item['status'] for item in res.json()['items']}
        self.assertEqual(statuses, {'pending'})

    def test_no_token_returns_401(self):
        res = self.client.get(self.URL)
        self.assertEqual(res.status_code, 401)

    def test_visitor_token_returns_403(self):
        visitor = User.objects.create_user(
            email='visitor-rpt@example.com', password='pw',
        )
        auth = auth_header_for(self.client, visitor)
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=auth)
        self.assertEqual(res.status_code, 403)

    def test_response_fields(self):
        res = self.client.get(self.URL, HTTP_AUTHORIZATION=self.auth)
        item = res.json()['items'][0]
        for field in ('id', 'status', 'reason', 'record_uuid', 'record_content',
                      'record_store_name', 'record_store_slug', 'created_at'):
            self.assertIn(field, item)


class OwnerReportStatusUpdateAPITests(APITestCase):
    def setUp(self):
        self.owner = make_owner(email='rpt-upd@example.com')
        self.other = make_owner(email='rpt-upd-other@example.com')
        self.store = Store.objects.create(owner=self.owner, name='매장', slug='rpt-upd-store')
        self.other_store = Store.objects.create(owner=self.other, name='타인', slug='rpt-upd-other-store')

        self.memory = Record.objects.create(store=self.store, content='메모')
        self.other_memory = Record.objects.create(store=self.other_store, content='타인 메모')

        self.report = RecordReport.objects.create(record=self.memory, reason='신고')
        self.other_report = RecordReport.objects.create(record=self.other_memory, reason='타인 신고')

        self.auth = auth_header_for(self.client, self.owner)

    def _url(self, pk):
        return reverse('owner-report-detail', args=[pk])

    def test_patch_resolved(self):
        res = self.client.patch(
            self._url(self.report.id), {'status': 'resolved'},
            HTTP_AUTHORIZATION=self.auth, format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'resolved')
        self.report.refresh_from_db()
        self.assertEqual(self.report.status, RecordReport.ReportStatus.RESOLVED)

    def test_patch_dismissed(self):
        res = self.client.patch(
            self._url(self.report.id), {'status': 'dismissed'},
            HTTP_AUTHORIZATION=self.auth, format='json',
        )
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()['status'], 'dismissed')

    def test_cannot_set_pending(self):
        res = self.client.patch(
            self._url(self.report.id), {'status': 'pending'},
            HTTP_AUTHORIZATION=self.auth, format='json',
        )
        self.assertEqual(res.status_code, 400)

    def test_other_owner_report_returns_404(self):
        res = self.client.patch(
            self._url(self.other_report.id), {'status': 'resolved'},
            HTTP_AUTHORIZATION=self.auth, format='json',
        )
        self.assertEqual(res.status_code, 404)

    def test_no_token_returns_401(self):
        res = self.client.patch(
            self._url(self.report.id), {'status': 'resolved'}, format='json',
        )
        self.assertEqual(res.status_code, 401)
