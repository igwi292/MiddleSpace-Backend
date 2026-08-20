"""
stores.views
────────────
공개 매장 조회와 관리자용 매장 CRUD 뷰.
"""

from collections import Counter

from django.db.models import F
from django.shortcuts import get_object_or_404, redirect
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views import View
from rest_framework import generics, mixins, permissions, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsOwner, IsStoreOwner
from stores.models import Store, StoreQRCode, StoreQRCodeScan
from stores.qr import build_store_public_url
from stores.serializers import PublicPlaceSerializer, StoreAnchorSerializer, StoreSerializer


VIBE_TOP_KEYWORDS = 20


class StoreViewSet(
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    mixins.ListModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = StoreSerializer
    permission_classes = [permissions.IsAuthenticated, IsOwner, IsStoreOwner]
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


class PublicAnchorListView(APIView):
    """
    GET /api/v1/public/places/{slug}/anchors/
    is_active=True 앵커만 반환. 응답 형태는 public memories와 동일 ({items: [...]}).
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, slug):
        store = get_object_or_404(Store, slug=slug, is_active=True)
        qs = store.anchors.filter(is_active=True)
        serializer = StoreAnchorSerializer(qs, many=True, context={'request': request})
        return Response({'items': serializer.data})


class PublicVibeView(APIView):
    """
    GET /api/v1/public/places/{slug}/vibe/
    approved & is_deleted=False & ai_analyzed_at IS NOT NULL 메모만 집계.
    - keywords: ai_keywords(list)를 flatten 후 상위 VIBE_TOP_KEYWORDS 개
    - sentiment_ratio: positive/neutral/negative 각 비율 (총합 1.0, 없으면 0.0)
    """

    permission_classes = [permissions.AllowAny]

    def get(self, request, slug):
        from records.models import Record

        store = get_object_or_404(Store, slug=slug, is_active=True)
        rows = (
            Record.objects.visible()
            .filter(store=store, ai_analyzed_at__isnull=False)
            .values_list('ai_keywords', 'ai_sentiment')
        )

        keyword_counter: Counter[str] = Counter()
        sentiment_counter: Counter[str] = Counter()
        for keywords, sentiment in rows:
            if isinstance(keywords, list):
                keyword_counter.update(str(k) for k in keywords if k)
            if sentiment:
                sentiment_counter[sentiment] += 1

        top_keywords = [
            {'tag': tag, 'count': count}
            for tag, count in keyword_counter.most_common(VIBE_TOP_KEYWORDS)
        ]

        total = sum(sentiment_counter.values())
        if total > 0:
            ratio = {
                label: round(sentiment_counter.get(label, 0) / total, 4)
                for label in ('positive', 'neutral', 'negative')
            }
        else:
            ratio = {'positive': 0.0, 'neutral': 0.0, 'negative': 0.0}

        return Response({
            'keywords': top_keywords,
            'sentiment_ratio': ratio,
        })
