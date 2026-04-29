"""
stores.views
────────────
공개 매장(=Place) 조회 뷰.
"""

from rest_framework import generics

from stores.models import Store
from stores.serializers import PublicPlaceSerializer


class PublicPlaceDetail(generics.RetrieveAPIView):
    """
    GET /api/v1/public/places/{slug}

    is_active=True 매장만 노출. 비활성 매장은 404로 응답해 외부 노출 차단.
    """

    queryset = Store.objects.filter(is_active=True)
    serializer_class = PublicPlaceSerializer
    lookup_field = 'slug'
