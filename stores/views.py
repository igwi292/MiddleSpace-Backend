"""
stores.views
────────────
공개 매장 조회와 관리자용 매장 CRUD 뷰.
"""

from rest_framework import generics, mixins, permissions, viewsets

from accounts.permissions import IsOwner
from stores.models import Store
from stores.serializers import PublicPlaceSerializer, StoreSerializer


class _IsStoreOwner(permissions.BasePermission):
    """오브젝트 레벨: 해당 매장의 owner인지 확인."""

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
    permission_classes = [permissions.IsAuthenticated, IsOwner, _IsStoreOwner]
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
