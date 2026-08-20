"""
stores.owner_views
──────────────────
사장님 전용 매장 조회·생성·수정 및 대시보드 통계 API.
"""

from urllib.parse import urlencode

from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOwner
from stores.models import Store, StoreAnchor
from stores.qr import build_qr_redirect_url, get_store_qr
from stores.serializers import (
    OwnerStoreDetailSerializer,
    OwnerStoreQRSerializer,
    OwnerStoreSerializer,
    StoreAnchorSerializer,
)


class OwnerStoreListCreateView(generics.ListCreateAPIView):
    """
    GET  /api/v1/owner/stores/  인증된 owner의 매장 목록 반환.
    POST /api/v1/owner/stores/  새 매장 생성 (owner 자동 설정).
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]
    pagination_class = None

    def get_queryset(self):
        return (
            Store.objects
            .filter(owner=self.request.user)
            .order_by('-created_at')
        )

    def get_serializer_class(self):
        if self.request.method == 'POST':
            return OwnerStoreDetailSerializer
        return OwnerStoreSerializer

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class OwnerStoreRetrieveUpdateView(generics.RetrieveUpdateAPIView):
    """
    GET   /api/v1/owner/stores/{slug}/  매장 상세 조회.
    PATCH /api/v1/owner/stores/{slug}/  매장 부분 수정 (PUT 미지원).
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]
    serializer_class = OwnerStoreDetailSerializer
    lookup_field = 'slug'
    http_method_names = ['get', 'patch', 'head', 'options']

    def get_queryset(self):
        return Store.objects.filter(owner=self.request.user)


class OwnerDashboardView(generics.GenericAPIView):
    """
    GET /api/v1/owner/accounts/dashboard/stats/  대시보드 집계 통계.

    pending_reports: 내 매장에 접수된 대기 중 신고 총합.
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request):
        from records.models import RecordReport

        owner_store_ids = (
            Store.objects
            .filter(owner=request.user)
            .values_list('id', flat=True)
        )
        pending_reports = RecordReport.objects.filter(
            record__store_id__in=owner_store_ids,
            status='pending',
        ).count()

        return Response({'pending_reports': pending_reports})


# ─────────────────────────────────────────────────
# StoreAnchor — 점주가 배치하는 AR 콘텐츠
# 스코핑 정책: OwnerStoreMemoryListView와 동일 — 본인 매장 아니면 404.
# ─────────────────────────────────────────────────


class OwnerStoreAnchorListCreateView(APIView):
    """
    GET  /api/v1/owner/stores/{slug}/anchors/
    POST /api/v1/owner/stores/{slug}/anchors/  (multipart 지원 — image 필드)
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        qs = store.anchors.all()
        serializer = StoreAnchorSerializer(qs, many=True, context={'request': request})
        return Response({'items': serializer.data})

    def post(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        serializer = StoreAnchorSerializer(data=request.data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        serializer.save(store=store)
        return Response(serializer.data, status=201)


class OwnerAnchorDetailView(generics.RetrieveUpdateDestroyAPIView):
    """
    GET    /api/v1/owner/anchors/{uuid}/
    PATCH  /api/v1/owner/anchors/{uuid}/
    DELETE /api/v1/owner/anchors/{uuid}/

    본인 소유 매장 앵커만 조회/수정/삭제 가능 (다른 owner 앵커는 404).
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]
    serializer_class = StoreAnchorSerializer
    lookup_field = 'uuid'
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']

    def get_queryset(self):
        return StoreAnchor.objects.filter(store__owner=self.request.user)


# ─────────────────────────────────────────────────
# QR 조회 (점주용)
# ─────────────────────────────────────────────────


class OwnerStoreQRView(APIView):
    """
    GET /api/v1/owner/stores/{slug}/qr/

    qr_image_url 정책: 서버에서 PNG를 생성하지 않고 외부 QR 생성 서비스
    (api.qrserver.com) URL을 반환한다. StoreSerializer와 동일 패턴이며
    신규 라이브러리 의존성이 없다. 자체 호스팅으로 전환할 경우
    이 뷰만 qrcode 라이브러리 기반 이미지 응답으로 교체하면 된다.
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        qr = get_store_qr(store)
        landing = build_qr_redirect_url(qr, request=request)
        query = urlencode({'size': '300x300', 'data': landing})
        qr_image_url = f'https://api.qrserver.com/v1/create-qr-code/?{query}'

        payload = {
            'token': qr.token,
            'qr_image_url': qr_image_url,
            'landing_url': landing,
            'scan_count': qr.scan_count,
            'last_scanned_at': qr.last_scanned_at,
            'is_active': qr.is_active,
        }
        return Response(OwnerStoreQRSerializer(payload).data)
