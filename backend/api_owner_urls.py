"""
backend.api_owner_urls
──────────────────────
사장님(=owner) 전용 인증 + 관리 API 라우팅.
"""

from django.urls import path

from accounts.views import (
    MeView,
    OwnerCookieTokenRefreshView,
    OwnerLoginView,
    OwnerLogoutAllView,
    OwnerLogoutView,
)
from records.owner_views import (
    OwnerMemoryApproveView,
    OwnerMemoryDeleteView,
    OwnerMemoryHideView,
    OwnerMemoryRejectView,
    OwnerStoreMemoryListView,
)
from stores.owner_views import OwnerStoreListView


urlpatterns = [
    # 인증 - 끝에 /를 꼭 붙여주세요!
    path('auth/login/', OwnerLoginView.as_view(), name='owner-auth-login'),
    path('auth/refresh/', OwnerCookieTokenRefreshView.as_view(), name='owner-auth-refresh'),
    path('auth/logout/', OwnerLogoutView.as_view(), name='owner-auth-logout'),
    path('auth/logout-all/', OwnerLogoutAllView.as_view(), name='owner-auth-logout-all'),
    path('me/', MeView.as_view(), name='owner-me'),

    # 매장 - 여기도 끝에 / 추가
    path('stores/', OwnerStoreListView.as_view(), name='owner-store-list'),
    path(
        'stores/<slug:slug>/memories/', # 여기도 끝에 /
        OwnerStoreMemoryListView.as_view(),
        name='owner-store-memory-list',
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
        'memories/<uuid:uuid>/', # 여기도 끝에 /
        OwnerMemoryDeleteView.as_view(),
        name='owner-memory-delete',
    ),
]