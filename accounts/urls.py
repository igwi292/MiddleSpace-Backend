"""
accounts.urls
─────────────
레거시 /api/accounts/* 라우팅.

이 경로들은 모두 /api/v1/owner/* 로 이전됐습니다.
응답마다 Deprecation: true 헤더가 포함됩니다.
"""
from django.urls import path

from .views import (
    LegacyDashboardStatsView,
    LegacyMeView,
    LegacyOwnerLoginView,
    LegacyOwnerProfileView,
    LegacyRegisterView,
    LegacyTokenRefreshView,
)

urlpatterns = [
    path('register/', LegacyRegisterView.as_view(), name='register'),
    path('login/', LegacyOwnerLoginView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', LegacyTokenRefreshView.as_view(), name='token_refresh'),
    path('me/', LegacyMeView.as_view(), name='me'),
    path('me/profile/', LegacyOwnerProfileView.as_view(), name='owner-profile'),
    path('dashboard/stats/', LegacyDashboardStatsView.as_view(), name='dashboard-stats'),
]
