"""
stores.owner_views
──────────────────
사장님 전용 매장 조회·생성·수정 및 대시보드 통계 API.
"""

from rest_framework import generics, permissions
from rest_framework.response import Response

from accounts.permissions import IsOwner
from stores.models import Store
from stores.serializers import OwnerStoreDetailSerializer, OwnerStoreSerializer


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
