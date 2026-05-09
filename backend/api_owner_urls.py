"""
backend.api_owner_urls
──────────────────────
사장님(=owner) 전용 인증 + 관리 API 라우팅.
"""

from django.urls import path

from accounts.views import MeView, OwnerCookieTokenRefreshView, OwnerLoginView, OwnerLogoutView
from records.owner_views import (
    OwnerMemoryApproveView,
    OwnerMemoryDeleteView,
    OwnerMemoryHideView,
    OwnerMemoryRejectView,
    OwnerStoreMemoryListView,
)
from stores.owner_views import OwnerStoreListView


urlpatterns = [
    # 인증
    path('auth/login', OwnerLoginView.as_view(), name='owner-auth-login'),
    path('auth/refresh', OwnerCookieTokenRefreshView.as_view(), name='owner-auth-refresh'),
    path('auth/logout', OwnerLogoutView.as_view(), name='owner-auth-logout'),
    path('me', MeView.as_view(), name='owner-me'),

    # 매장
    path('stores', OwnerStoreListView.as_view(), name='owner-store-list'),
    path(
        'stores/<slug:slug>/memories',
        OwnerStoreMemoryListView.as_view(),
        name='owner-store-memory-list',
    ),

    # 메모 액션
    path(
        'memories/<uuid:uuid>/approve',
        OwnerMemoryApproveView.as_view(),
        name='owner-memory-approve',
    ),
    path(
        'memories/<uuid:uuid>/reject',
        OwnerMemoryRejectView.as_view(),
        name='owner-memory-reject',
    ),
    path(
        'memories/<uuid:uuid>/hide',
        OwnerMemoryHideView.as_view(),
        name='owner-memory-hide',
    ),
    path(
        'memories/<uuid:uuid>',
        OwnerMemoryDeleteView.as_view(),
        name='owner-memory-delete',
    ),
]
