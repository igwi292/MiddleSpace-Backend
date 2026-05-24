"""
records.owner_views
───────────────────
사장님 전용 메모 관리 — 목록 / approve / reject / hide / soft-delete.

권한: IsAuthenticated + IsOwner.
스코핑: 항상 store__owner=request.user 로 필터 → 다른 owner 메모 접근 시 404.

액션 시 신고 자동 처리 정책:
  approve / reject → pending 신고를 dismissed 로 전환
  hide    / delete → pending 신고를 resolved  로 전환
  (이미 처리된 신고는 변경 안 함)
"""

from django.db import transaction
from django.db.models import Count
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import permissions, status as http_status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOwner
from records.models import Record, RecordReport
from records.serializers import OwnerMemorySerializer
from stores.models import Store


# 응답 한도 — owner가 자기 매장 메모 다 가져올 수 있어야 하니 약간 넉넉히
OWNER_LIST_MAX = 1000


class OwnerStoreMemoryListView(APIView):
    """
    GET /api/v1/owner/stores/{slug}/memories
    - status= 필터 가능 (PENDING/APPROVED/REJECTED/HIDDEN, 대소문자 상관없음)
    - 본인 매장 아니면 404
    - is_deleted=False만 (soft-deleted 메모는 별도 ?include_deleted=true 가능 — 미구현)
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request, slug):
        store = get_object_or_404(Store, slug=slug, owner=request.user)
        qs = (
            Record.objects.filter(store=store)
            .select_related('store')
            .prefetch_related('images')
            .annotate(report_count=Count('reports'))
            .order_by('-created_at')
        )
        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param.lower())
        memories = list(qs[:OWNER_LIST_MAX])
        serializer = OwnerMemorySerializer(
            memories, many=True, context={'request': request},
        )
        return Response({'items': serializer.data})


class OwnerMemoryListView(APIView):
    """
    GET /api/v1/owner/memories/
    사장님이 소유한 모든 매장의 메모를 통합 조회.
    - status= 필터 가능 (PENDING/APPROVED/REJECTED/HIDDEN, 대소문자 상관없음)
    - 최신순 정렬, 최대 OWNER_LIST_MAX 건
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def get(self, request):
        qs = (
            Record.objects.filter(store__owner=request.user)
            .select_related('store')
            .prefetch_related('images')
            .annotate(report_count=Count('reports'))
            .order_by('-created_at')
        )
        status_param = request.query_params.get('status')
        if status_param:
            qs = qs.filter(status=status_param.lower())
        memories = list(qs[:OWNER_LIST_MAX])
        serializer = OwnerMemorySerializer(
            memories, many=True, context={'request': request},
        )
        return Response({'items': serializer.data})


# ─────────────────────────────────────────────────
# 액션: approve / reject / hide
# ─────────────────────────────────────────────────


class _OwnerMemoryActionView(APIView):
    """approve/reject/hide 공통 부모. target_status / report_resolution만 다르게 지정."""

    permission_classes = [permissions.IsAuthenticated, IsOwner]
    target_status: str = ''
    report_resolution: str = ''  # pending 신고를 전환할 상태

    def _get_memory(self, request, memory_uuid) -> Record:
        # store__owner 스코프 — 다른 owner의 메모는 404
        return get_object_or_404(
            Record.objects.select_related('store').filter(
                store__owner=request.user,
            ),
            uuid=memory_uuid,
        )

    def post(self, request, uuid):
        memory = self._get_memory(request, uuid)
        with transaction.atomic():
            memory.status = self.target_status
            memory.save(update_fields=['status', 'updated_at'])
            if self.report_resolution:
                RecordReport.objects.filter(
                    record=memory,
                    status=RecordReport.ReportStatus.PENDING,
                ).update(status=self.report_resolution)
        memory = (
            Record.objects.select_related('store')
            .prefetch_related('images')
            .get(pk=memory.pk)
        )
        serializer = OwnerMemorySerializer(memory, context={'request': request})
        return Response(serializer.data)


class OwnerMemoryApproveView(_OwnerMemoryActionView):
    target_status = Record.Status.APPROVED
    report_resolution = RecordReport.ReportStatus.DISMISSED


class OwnerMemoryRejectView(_OwnerMemoryActionView):
    target_status = Record.Status.REJECTED
    report_resolution = RecordReport.ReportStatus.DISMISSED


class OwnerMemoryHideView(_OwnerMemoryActionView):
    target_status = Record.Status.HIDDEN
    report_resolution = RecordReport.ReportStatus.RESOLVED


# ─────────────────────────────────────────────────
# 소프트 삭제
# ─────────────────────────────────────────────────


class OwnerMemoryDeleteView(APIView):
    """
    DELETE /api/v1/owner/memories/{uuid}
    is_deleted=True + deleted_at=now 로 마킹 (실제 삭제 X).
    pending 신고는 resolved 로 자동 전환.
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]

    def delete(self, request, uuid):
        memory = get_object_or_404(
            Record.objects.filter(store__owner=request.user),
            uuid=uuid,
        )
        with transaction.atomic():
            memory.is_deleted = True
            memory.deleted_at = timezone.now()
            memory.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
            RecordReport.objects.filter(
                record=memory,
                status=RecordReport.ReportStatus.PENDING,
            ).update(status=RecordReport.ReportStatus.RESOLVED)
        return Response(status=http_status.HTTP_204_NO_CONTENT)
