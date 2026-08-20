"""
backend.api_public_urls
───────────────────────
공개(=비인증) API 라우팅 모음.

별도 Django 앱을 만들지 않고 단일 모듈로 두는 이유 (결정사항 #5):
- INSTALLED_APPS / migrations 부담 회피
- 라우팅만 모이므로 한 파일로 충분
"""

from django.urls import path

from records.views import (
    PublicMemoryListView,
    PublicMemoryReportCreateView,
    PublicUploadCreateView,
)
from stores.views import PublicAnchorListView, PublicPlaceDetail, PublicVibeView

urlpatterns = [
    # GET /api/v1/public/places/{slug}
    path('places/<slug:slug>', PublicPlaceDetail.as_view(), name='public-place-detail'),
    # GET / POST /api/v1/public/places/{slug}/memories
    path(
        'places/<slug:slug>/memories',
        PublicMemoryListView.as_view(),
        name='public-memory-list',
    ),
    # GET /api/v1/public/places/{slug}/anchors/
    path(
        'places/<slug:slug>/anchors/',
        PublicAnchorListView.as_view(),
        name='public-anchor-list',
    ),
    # GET /api/v1/public/places/{slug}/vibe/
    path(
        'places/<slug:slug>/vibe/',
        PublicVibeView.as_view(),
        name='public-vibe',
    ),
    # POST /api/v1/public/memories/{uuid}/reports
    path(
        'memories/<uuid:uuid>/reports',
        PublicMemoryReportCreateView.as_view(),
        name='public-memory-report',
    ),
    # POST /api/v1/public/uploads
    path('uploads', PublicUploadCreateView.as_view(), name='public-upload'),
]
