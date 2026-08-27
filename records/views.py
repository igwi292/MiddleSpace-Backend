"""
records.views
─────────────
공개 메모 조회/작성/이미지 업로드와 관리자용 기록 관리 뷰.
"""

import os
import uuid as uuid_lib

from django.core.files.storage import default_storage
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from PIL import Image
from rest_framework import generics, permissions, status as http_status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.permissions import IsOwner, IsRecordStoreOwner
from common.grid import cells_within_radius, parse_cells_param
from records.ai import analyze_record_async
from records.models import Record, RecordImage, RecordReport
from records.serializers import (
    PublicMemoryCreateSerializer,
    PublicMemoryReportSerializer,
    PublicMemorySerializer,
    PublicUploadInputSerializer,
    RecordSerializer,
    RecordStatusUpdateSerializer,
)
from stores.models import Store


MAX_CELLS = 50
MAX_RADIUS_M = 200
MAX_RESULTS = 500


class PublicMemoryListView(APIView):
    """
    GET  /api/v1/public/places/{slug}/memories  — 조회 (셀/반경 두 모드)
    POST /api/v1/public/places/{slug}/memories  — 작성 (rate-limited)
    """

    permission_classes = [permissions.AllowAny]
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

        if cells_param:
            try:
                cells = parse_cells_param(cells_param, max_cells=MAX_CELLS)
            except ValueError as e:
                return Response({'detail': str(e)}, status=http_status.HTTP_400_BAD_REQUEST)
            if not cells:
                return Response({'items': []})
            qs = qs.filter(self._cells_q(cells))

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

    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug, is_active=True)

        serializer = PublicMemoryCreateSerializer(
            data=request.data,
            context={'store': store, 'request': request},
        )
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        record = Record.objects.create(
            store=store,
            latitude=data.get('lat'),
            longitude=data.get('lng'),
            anchor_x=data.get('anchor_x'),
            anchor_y=data.get('anchor_y'),
            anchor_z=data.get('anchor_z'),
            author_nickname=data['author_nickname'],
            visitor_name=data.get('author_nickname', ''),
            content=data['content'],
            sticker_type=data.get('sticker_type', Record.StickerType.NONE),
        )

        for key in data.get('image_keys', []) or []:
            img = RecordImage(record=record, object_key=key)
            img.image.name = key
            img.save()

        record = (
            Record.objects
            .prefetch_related('images')
            .select_related('store')
            .get(pk=record.pk)
        )
        response_serializer = PublicMemorySerializer(
            record, context={'request': request},
        )

        # 사용자를 LLM 응답만큼 기다리게 하지 말 것.
        # 응답은 즉시 반환하고, 백그라운드 스레드에서 Gemini 분석을 돌린다.
        analyze_record_async(record.pk)

        return Response(response_serializer.data, status=http_status.HTTP_201_CREATED)


class PublicUploadCreateView(APIView):
    """
    POST /api/v1/public/uploads
    Content-Type: multipart/form-data
    Body field: file
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'public_upload'

    def post(self, request):
        serializer = PublicUploadInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        upload = serializer.validated_data['file']

        ext = os.path.splitext(upload.name)[1].lower()
        now = timezone.now()
        relative_key = (
            f'uploads/{now.year}/{now.month:02d}/{uuid_lib.uuid4().hex}{ext}'
        )

        upload.seek(0)
        with Image.open(upload) as img:
            width, height = img.size
        upload.seek(0)

        saved_key = default_storage.save(relative_key, upload)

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


class PublicMemoryReportCreateView(APIView):
    """
    POST /api/v1/public/memories/{uuid}/reports
    공개 중인 메모만 신고 가능하다.
    """

    permission_classes = [permissions.AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = 'memory_report'

    def post(self, request, uuid):
        record = get_object_or_404(
            Record.objects.visible().filter(store__is_active=True),
            uuid=uuid,
        )
        serializer = PublicMemoryReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        RecordReport.objects.create(
            record=record,
            reason=serializer.validated_data.get('reason', ''),
        )
        return Response({'ok': True}, status=http_status.HTTP_201_CREATED)


class RecordListView(generics.ListAPIView):
    serializer_class = RecordSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get_queryset(self):
        status_filter = self.request.query_params.get('status')
        qs = (
            Record.all_objects
            .filter(store__owner=self.request.user)
            .select_related('store')
            .annotate(report_count=Count('reports'))
        )
        if status_filter == 'deleted':
            return qs.filter(is_deleted=True)
        if status_filter:
            return qs.filter(status=status_filter, is_deleted=False)
        return qs.filter(is_deleted=False)


class RecordStatusUpdateView(generics.GenericAPIView):
    serializer_class = RecordStatusUpdateSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner, IsRecordStoreOwner]
    lookup_field = 'uuid'

    def get_queryset(self):
        # select_related('store') 필수 — IsRecordStoreOwner.has_object_permission 이 obj.store.owner_id 참조
        return Record.all_objects.filter(store__owner=self.request.user).select_related('store')

    def patch(self, request, uuid):
        record = self.get_object()
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        new_status = serializer.validated_data['status']
        if new_status == 'deleted':
            record.is_deleted = True
            record.deleted_at = timezone.now()
        else:
            record.status = new_status
            record.is_deleted = False
            record.deleted_at = None
        record.save()

        return Response(RecordSerializer(record).data)
