"""
stores.views
────────────
공개 매장 조회와 관리자용 매장 CRUD 뷰.
"""

from django.db.models import F
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views import View
from rest_framework import generics, mixins, permissions, viewsets

from stores.models import Store, StoreQRCode, StoreQRCodeScan
from stores.qr import build_store_public_url
from stores.serializers import PublicPlaceSerializer, StoreSerializer


class IsStoreOwner(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        return obj.owner == request.user


class StoreViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = StoreSerializer
    permission_classes = [permissions.IsAuthenticated, IsStoreOwner]
    lookup_field = 'uuid'

    def get_queryset(self):
        return Store.objects.filter(owner=self.request.user)

    def perform_create(self, serializer):
        serializer.save(owner=self.request.user)


class PublicPlaceDetail(generics.RetrieveAPIView):
    """
    GET /api/v1/public/places/{slug}

    is_active=True 매장만 노출. 비활성 매장은 404로 응답해 외부 노출 차단.
    """

    permission_classes = [permissions.AllowAny]
    queryset = Store.objects.filter(is_active=True)
    serializer_class = PublicPlaceSerializer
    lookup_field = 'slug'


class StoreQRCodeRedirectView(View):
    """
    GET /q/{token}/
    QR 스캔을 기록한 뒤 실제 사용자 매장 페이지로 이동시킨다.
    """

    def get(self, request, token):
        qr = get_object_or_404(
            StoreQRCode.objects.select_related('store'),
            token=token,
            is_active=True,
            store__is_active=True,
        )
        now = timezone.now()
        StoreQRCode.objects.filter(pk=qr.pk).update(
            scan_count=F('scan_count') + 1,
            last_scanned_at=now,
            updated_at=now,
        )
        StoreQRCodeScan.objects.create(
            qr=qr,
            ip_hash=self._ip_hash(request),
            user_agent=request.META.get('HTTP_USER_AGENT', '')[:255],
        )
        return redirect(build_store_public_url(qr.store))

    @staticmethod
    def _ip_hash(request) -> str:
        forwarded = request.META.get('HTTP_X_FORWARDED_FOR', '')
        ip = (
            forwarded.split(',')[0].strip()
            if forwarded else request.META.get('REMOTE_ADDR', '')
        )
        return salted_hmac('store_qr_scan_ip', ip).hexdigest() if ip else ''
