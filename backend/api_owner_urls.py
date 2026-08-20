"""
backend.api_owner_urls
──────────────────────
사장님(=owner) 전용 인증 + 관리 API 라우팅.
"""

from django.urls import path

from accounts.views import (
    EmailVerificationConfirmView,
    EmailVerificationRequestView,
    MeView,
    OwnerAccountView,
    OwnerCookieTokenRefreshView,
    OwnerLoginView,
    OwnerLogoutAllView,
    OwnerLogoutView,
    PasswordChangeView,
    PasswordResetConfirmView,
    PasswordResetRequestView,
    RegisterView,
)
from records.owner_views import (
    OwnerMemoryAnalysisView,
    OwnerMemoryApproveView,
    OwnerMemoryDeleteView,
    OwnerMemoryHideView,
    OwnerMemoryListView,
    OwnerMemoryRejectView,
    OwnerReportListView,
    OwnerReportStatusUpdateView,
    OwnerStoreMemoryListView,
)
from stores.owner_views import (
    OwnerAnchorDetailView,
    OwnerDashboardView,
    OwnerStoreAnchorListCreateView,
    OwnerStoreListCreateView,
    OwnerStoreQRView,
    OwnerStoreRetrieveUpdateView,
)


urlpatterns = [
    # 인증 - 끝에 /를 꼭 붙여주세요!
    path('auth/register/', RegisterView.as_view(), name='owner-auth-register'),
    path('auth/login/', OwnerLoginView.as_view(), name='owner-auth-login'),
    path('auth/refresh/', OwnerCookieTokenRefreshView.as_view(), name='owner-auth-refresh'),
    path('auth/logout/', OwnerLogoutView.as_view(), name='owner-auth-logout'),
    path('auth/logout-all/', OwnerLogoutAllView.as_view(), name='owner-auth-logout-all'),

    # 비밀번호 변경 / 재설정
    path('auth/password/change/', PasswordChangeView.as_view(), name='owner-password-change'),
    path('auth/password/reset/request/', PasswordResetRequestView.as_view(), name='owner-password-reset-request'),
    path('auth/password/reset/confirm/', PasswordResetConfirmView.as_view(), name='owner-password-reset-confirm'),

    # 이메일 인증
    path('auth/verify-email/request/', EmailVerificationRequestView.as_view(), name='owner-verify-email-request'),
    path('auth/verify-email/confirm/', EmailVerificationConfirmView.as_view(), name='owner-verify-email-confirm'),

    path('accounts/me/', MeView.as_view(), name='owner-me'),
    path('account/', OwnerAccountView.as_view(), name='owner-account'),

    # 대시보드 통계
    path('accounts/dashboard/stats/', OwnerDashboardView.as_view(), name='owner-dashboard'),

    # 매장 목록 + 생성
    path('stores/', OwnerStoreListCreateView.as_view(), name='owner-store-list'),
    # 매장 상세 + 수정
    path('stores/<str:slug>/', OwnerStoreRetrieveUpdateView.as_view(), name='owner-store-detail'),
    # 매장별 메모 목록
    path(
        'stores/<str:slug>/memories/',
        OwnerStoreMemoryListView.as_view(),
        name='owner-store-memory-list',
    ),

    # 매장별 앵커 목록 + 생성
    path(
        'stores/<str:slug>/anchors/',
        OwnerStoreAnchorListCreateView.as_view(),
        name='owner-store-anchor-list',
    ),
    # 앵커 상세/수정/삭제
    path(
        'anchors/<uuid:uuid>/',
        OwnerAnchorDetailView.as_view(),
        name='owner-anchor-detail',
    ),

    # 매장 QR 조회
    path(
        'stores/<str:slug>/qr/',
        OwnerStoreQRView.as_view(),
        name='owner-store-qr',
    ),

    # 전 매장 통합 메모 목록
    path('memories/', OwnerMemoryListView.as_view(), name='owner-memory-list'),

    # AI 분석 결과 수신
    path(
        'memories/<uuid:uuid>/analysis/',
        OwnerMemoryAnalysisView.as_view(),
        name='owner-memory-analysis',
    ),

    # 메모 액션 - 마찬가지로 끝에 /
    path(
        'memories/<uuid:uuid>/approve/',
        OwnerMemoryApproveView.as_view(),
        name='owner-memory-approve',
    ),
    path(
        'memories/<uuid:uuid>/reject/',
        OwnerMemoryRejectView.as_view(),
        name='owner-memory-reject',
    ),
    path(
        'memories/<uuid:uuid>/hide/',
        OwnerMemoryHideView.as_view(),
        name='owner-memory-hide',
    ),
    path(
        'memories/<uuid:uuid>/',
        OwnerMemoryDeleteView.as_view(),
        name='owner-memory-delete',
    ),

    # 신고 목록 + 상태 변경
    path('reports/', OwnerReportListView.as_view(), name='owner-report-list'),
    path('reports/<int:pk>/', OwnerReportStatusUpdateView.as_view(), name='owner-report-detail'),
]
