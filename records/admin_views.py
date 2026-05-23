"""
records.admin_views
───────────────────
관리자(is_staff) 전용 신고 관리 API.

기능:
  1. 신고된 메모 목록 전체 조회 (페이지네이션)
  2. 신고 처리 상태 변경 (PATCH)
  3. 문제 메모 소프트 삭제 / 숨김 처리 (DELETE · POST)

권한: IsAdminUser (is_staff=True 사용자만 접근 가능)
"""

from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status as http_status
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from records.models import Record, RecordReport
from records.serializers import AdminReportSerializer, AdminReportStatusUpdateSerializer


# ─────────────────────────────────────────────────
# 기능 1: 신고 목록 조회
# ─────────────────────────────────────────────────


class AdminReportListView(generics.ListAPIView):
    """
    GET /api/v1/admin/reports/
    신고 전체 목록. DRF 기본 PageNumberPagination(20개) 적용.

    Query params:
      - status : pending | resolved | dismissed (필터링)
    """

    permission_classes = [permissions.IsAdminUser]
    serializer_class = AdminReportSerializer

    def get_queryset(self):
        qs = (
            RecordReport.objects
            .select_related('record', 'record__store')
            .order_by('-created_at')
        )
        status_param = self.request.query_params.get('status')
        if status_param:
            status_param = status_param.strip().lower()
            if status_param not in RecordReport.ReportStatus.values:
                raise ValidationError({
                    'status': (
                        f'유효하지 않은 값입니다. '
                        f'허용: {RecordReport.ReportStatus.values}'
                    ),
                })
            qs = qs.filter(status=status_param)
        return qs


# ─────────────────────────────────────────────────
# 기능 2: 신고 처리 상태 변경
# ─────────────────────────────────────────────────


class AdminReportStatusUpdateView(APIView):
    """
    PATCH /api/v1/admin/reports/{id}/
    신고 처리 상태(status)를 변경한다.
    Body: {"status": "resolved" | "dismissed" | "pending"}
    """

    permission_classes = [permissions.IsAdminUser]

    def patch(self, request, report_id):
        report = get_object_or_404(
            RecordReport.objects.select_related('record', 'record__store'),
            pk=report_id,
        )
        serializer = AdminReportStatusUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report.status = serializer.validated_data['status']
        report.save(update_fields=['status', 'updated_at'])
        return Response(AdminReportSerializer(report).data)


# ─────────────────────────────────────────────────
# 기능 3: 문제 메모 처리 (소프트 삭제 / 숨김)
# ─────────────────────────────────────────────────


class AdminMemoryDeleteView(APIView):
    """
    DELETE /api/v1/admin/memories/{uuid}/
    메모를 소프트 삭제한다 (is_deleted=True, deleted_at=now).
    이미 삭제된 메모도 관리자는 재처리할 수 있도록 all_objects 사용.
    """

    permission_classes = [permissions.IsAdminUser]

    def delete(self, request, uuid):
        memory = get_object_or_404(Record.all_objects, uuid=uuid)
        memory.is_deleted = True
        memory.deleted_at = timezone.now()
        memory.save(update_fields=['is_deleted', 'deleted_at', 'updated_at'])
        return Response(status=http_status.HTTP_204_NO_CONTENT)


class AdminMemoryHideView(APIView):
    """
    POST /api/v1/admin/memories/{uuid}/hide/
    메모 상태를 HIDDEN으로 변경한다 (삭제 없이 노출만 차단).
    소프트 삭제된 메모는 대상 외 (404).
    """

    permission_classes = [permissions.IsAdminUser]

    def post(self, request, uuid):
        memory = get_object_or_404(Record.objects, uuid=uuid)
        memory.status = Record.Status.HIDDEN
        memory.save(update_fields=['status', 'updated_at'])
        return Response(
            {'uuid': str(memory.uuid), 'status': memory.status},
            status=http_status.HTTP_200_OK,
        )
