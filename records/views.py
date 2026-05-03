"""
records.views
─────────────
공개 메모 조회 / 작성 / 이미지 업로드 뷰.
"""

import os
import uuid as uuid_lib

from django.core.files.storage import default_storage
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from PIL import Image
from rest_framework import status as http_status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.grid import cells_within_radius, parse_cells_param
from records.models import Record, RecordImage
from records.serializers import (
    PublicMemoryCreateSerializer,
    PublicMemorySerializer,
    PublicUploadInputSerializer,
)
from stores.models import Store


# 공개 API 가드 — 악의적/실수로 인한 과도 호출 방지
MAX_CELLS = 50            # parse_cells_param 통과 한계
MAX_RADIUS_M = 200        # 반경 모드 상한
MAX_RESULTS = 500         # 응답 hard cap


class PublicMemoryListView(APIView):
    """
    GET  /api/v1/public/places/{slug}/memories  — 조회 (셀/반경 두 모드)
    POST /api/v1/public/places/{slug}/memories  — 작성 (rate-limited)

    GET: status='approved' + is_deleted=False만 노출. 비-GPS 메모 제외.
    POST: bbox 검증 통과 시에만 저장. 매장 require_approval에 따라 status 자동.
    """

    # POST에만 스로틀링 적용 (get_throttles에서 분기)
    throttle_scope = 'memory_create'

    def get_throttles(self):
        if self.request.method == 'POST':
            return [ScopedRateThrottle()]
        return []

    def get(self, request, slug):
        store = get_object_or_404(Store, slug=slug, is_active=True)

        mode = request.query_params.get('mode')

        # mode=anchor: AR 마커 origin 기준 좌표를 가진 메모만 (셀/반경 무관)
        if mode == 'anchor':
            qs = (
                Record.objects.visible()
                .filter(
                    store=store,
                    anchor_x__isnull=False,
                    anchor_y__isnull=False,
                    anchor_z__isnull=False,
                )
                .select_related('store')
                .prefetch_related('images')
                .order_by('-created_at')[:MAX_RESULTS]
            )
            serializer = PublicMemorySerializer(
                list(qs), many=True, context={'request': request},
            )
            return Response({'items': serializer.data})

        # 기본 쿼리셋: 매장의 visible(approved + not deleted) GPS 메모만
        qs = (
            Record.objects.visible()
            .filter(
                store=store,
                grid_x__isnull=False,
                grid_y__isnull=False,
                latitude__isnull=False,
                longitude__isnull=False,
            )
            .select_related('store')
            .prefetch_related('images')
        )

        cells_param = request.query_params.get('cells')
        lat_param = request.query_params.get('lat')

        # ── Mode A: cells ────────────────────────────────────
        if cells_param:
            try:
                cells = parse_cells_param(cells_param, max_cells=MAX_CELLS)
            except ValueError as e:
                return Response({'detail': str(e)}, status=http_status.HTTP_400_BAD_REQUEST)
            if not cells:
                return Response({'items': []})
            qs = qs.filter(self._cells_q(cells))

        # ── Mode B: radius ───────────────────────────────────
        elif lat_param is not None:
            try:
                lat = float(lat_param)
                lng = float(request.query_params['lng'])
                radius_m = float(request.query_params.get('radius_m', 30))
            except (KeyError, ValueError, TypeError):
                return Response(
                    {'detail': 'lat, lng, radius_m must be numeric'},
                    status=http_status.HTTP_400_BAD_REQUEST,
                )
            if radius_m <= 0 or radius_m > MAX_RADIUS_M:
                return Response(
                    {'detail': f'radius_m must be in (0, {MAX_RADIUS_M}]'},
                    status=http_status.HTTP_400_BAD_REQUEST,
                )
            if not store.has_grid:
                return Response({'items': []})
            cells = cells_within_radius(store, lat, lng, radius_m)
            qs = qs.filter(self._cells_q(cells))

        # else: 전체 (최대 500)

        memories = list(qs.order_by('-created_at')[:MAX_RESULTS])
        serializer = PublicMemorySerializer(
            memories, many=True, context={'request': request},
        )
        return Response({'items': serializer.data})

    @staticmethod
    def _cells_q(cells: list[tuple[int, int]]) -> Q:
        q = Q()
        for gx, gy in cells:
            q |= Q(grid_x=gx, grid_y=gy)
        return q

    # ── POST: 메모 작성 ────────────────────────────────────

    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug, is_active=True)

        serializer = PublicMemoryCreateSerializer(
            data=request.data,
            context={'store': store, 'request': request},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        # Record 생성 — save()에서 grid_x/y 자동 계산 + status 자동 결정
        record = Record.objects.create(
            store=store,
            latitude=data.get('lat'),
            longitude=data.get('lng'),
            anchor_x=data.get('anchor_x'),
            anchor_y=data.get('anchor_y'),
            anchor_z=data.get('anchor_z'),
            author_nickname=data['author_nickname'],
            content=data['content'],
            sticker_type=data.get('sticker_type', Record.StickerType.NONE),
            # author=None — 익명 작성
        )

        # 이미지 키 → RecordImage 행 생성
        # 1-step 업로드 결정(#4)에 따라 image.name = object_key 동일하게 설정.
        # PR5에서 실제 업로드 엔드포인트가 이 키를 발급한다.
        for key in data.get('image_keys', []) or []:
            img = RecordImage(record=record, object_key=key)
            img.image.name = key
            img.save()

        # 응답: 동일 시리얼라이저로 read-side 형태 반환
        record = (
            Record.objects
            .prefetch_related('images')
            .select_related('store')
            .get(pk=record.pk)
        )
        response_serializer = PublicMemorySerializer(
            record, context={'request': request},
        )
        return Response(response_serializer.data, status=http_status.HTTP_201_CREATED)


# ─────────────────────────────────────────────────
# POST /api/v1/public/uploads — 1-step multipart
# ─────────────────────────────────────────────────


class PublicUploadCreateView(APIView):
    """
    POST /api/v1/public/uploads
    Content-Type: multipart/form-data
    Body field: file

    응답:
    {
      "object_key": "uploads/2026/04/<uuid>.jpg",
      "url": "http://host/media/uploads/2026/04/<uuid>.jpg",
      "width": 1024,
      "height": 768
    }

    클라이언트는 받은 object_key를 메모 작성 POST의 image_keys에 포함해 전송.
    PR7에서 S3 + presigned URL로 전환할 때 응답에 upload_url/method/headers를
    추가하면 클라이언트는 PUT 한 번 더 하는 형태로 자연 확장 가능.
    """

    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'public_upload'

    def post(self, request):
        serializer = PublicUploadInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data['file']

        # 저장 경로: uploads/<YYYY>/<MM>/<32hex>.<ext>
        ext = os.path.splitext(upload.name)[1].lower()
        now = timezone.now()
        relative_key = (
            f'uploads/{now.year}/{now.month:02d}/{uuid_lib.uuid4().hex}{ext}'
        )

        # 디스크 저장 (default_storage = local FileSystemStorage)
        saved_key = default_storage.save(relative_key, upload)

        # 이미지 dimension 추출
        upload.seek(0)
        with Image.open(upload) as img:
            width, height = img.size

        # 절대 URL 빌드
        url = default_storage.url(saved_key)
        if not url.startswith(('http://', 'https://')):
            url = request.build_absolute_uri(url)

        return Response(
            {
                'object_key': saved_key,
                'url': url,
                'width': width,
                'height': height,
            },
            status=http_status.HTTP_201_CREATED,
        )
