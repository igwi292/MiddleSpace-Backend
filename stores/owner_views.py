"""
stores.owner_views
──────────────────
사장님 전용 매장 조회.
"""

from rest_framework import generics, permissions

from accounts.permissions import IsOwner
from stores.models import Store
from stores.serializers import OwnerStoreSerializer


class OwnerStoreListView(generics.ListAPIView):
    """
    GET /api/v1/owner/stores
    인증된 owner의 매장만 반환 (다른 owner의 매장은 절대 노출 안 됨).
    """

    permission_classes = [permissions.IsAuthenticated, IsOwner]
    serializer_class = OwnerStoreSerializer
    pagination_class = None

    def get_queryset(self):
        return (
            Store.objects
            .filter(owner=self.request.user)
            .order_by('-created_at')
        )
