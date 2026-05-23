"""
backend.api_admin_urls
──────────────────────
관리자(is_staff) 전용 API 라우팅.
모든 뷰는 IsAdminUser 권한 클래스로 보호된다.

접두사: /api/v1/admin/
"""

from django.urls import path

from records.admin_views import (
    AdminMemoryDeleteView,
    AdminMemoryHideView,
    AdminReportListView,
    AdminReportStatusUpdateView,
)

urlpatterns = [
    # 신고 목록 조회 (GET, 페이지네이션)
    path('reports/', AdminReportListView.as_view(), name='admin-report-list'),

    # 신고 처리 상태 변경 (PATCH)
    path('reports/<int:report_id>/', AdminReportStatusUpdateView.as_view(), name='admin-report-status-update'),

    # 문제 메모 소프트 삭제 (DELETE)
    path('memories/<uuid:uuid>/', AdminMemoryDeleteView.as_view(), name='admin-memory-delete'),

    # 문제 메모 숨김 처리 (POST)
    path('memories/<uuid:uuid>/hide/', AdminMemoryHideView.as_view(), name='admin-memory-hide'),
]
