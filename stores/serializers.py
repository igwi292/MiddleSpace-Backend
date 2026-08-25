"""
stores.serializers
──────────────────
매장 공개/관리 API 시리얼라이저.
"""

from urllib.parse import urlencode

from rest_framework import serializers

from stores.models import Store, StoreAnchor
from stores.qr import build_qr_redirect_url, build_store_public_url, get_store_qr


class StoreSerializer(serializers.ModelSerializer):
    """관리자용 매장 CRUD 시리얼라이저."""
    public_url = serializers.SerializerMethodField()
    qr_redirect_url = serializers.SerializerMethodField()
    qr_url = serializers.SerializerMethodField()
    qr_scan_count = serializers.SerializerMethodField()
    qr_last_scanned_at = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = [
            'uuid', 'name', 'slug', 'business_number',
            'description', 'location', 'theme',
            'require_approval', 'is_active',
            'public_url', 'qr_redirect_url', 'qr_url', 'created_at', 'updated_at',
            'qr_scan_count', 'qr_last_scanned_at',
        ]
        read_only_fields = [
            'uuid', 'slug', 'public_url', 'qr_redirect_url',
            'qr_url', 'qr_scan_count', 'qr_last_scanned_at',
            'created_at', 'updated_at',
        ]

    def get_public_url(self, obj):
        return build_store_public_url(obj)

    def get_qr_redirect_url(self, obj):
        request = self.context.get('request')
        return build_qr_redirect_url(get_store_qr(obj), request=request)

    def get_qr_url(self, obj):
        query = urlencode({'size': '200x200', 'data': self.get_qr_redirect_url(obj)})
        return (
            'https://api.qrserver.com/v1/create-qr-code/'
            f'?{query}'
        )

    def get_qr_scan_count(self, obj):
        return get_store_qr(obj).scan_count

    def get_qr_last_scanned_at(self, obj):
        return get_store_qr(obj).last_scanned_at


class OwnerStoreSerializer(serializers.ModelSerializer):
    """사장님 매장 목록용. pending 메모 개수 포함."""
    place_id = serializers.UUIDField(source='uuid', read_only=True)
    pending_count = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = [
            'place_id', 'slug', 'name', 'is_active',
            'theme', 'require_approval',
            'pending_count', 'created_at',
        ]

    def get_pending_count(self, obj: Store) -> int:
        return obj.records.filter(status='pending').count()


class OwnerStoreDetailSerializer(serializers.ModelSerializer):
    """사장님 매장 생성·수정·상세 조회용. QR·공개 URL 포함."""
    place_id = serializers.UUIDField(source='uuid', read_only=True)
    public_url = serializers.SerializerMethodField()
    qr_redirect_url = serializers.SerializerMethodField()
    qr_url = serializers.SerializerMethodField()
    qr_scan_count = serializers.SerializerMethodField()
    qr_last_scanned_at = serializers.SerializerMethodField()
    pending_count = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = [
            'place_id', 'slug', 'name', 'business_number',
            'description', 'location', 'theme',
            'require_approval', 'is_active',
            'public_url', 'qr_redirect_url', 'qr_url',
            'qr_scan_count', 'qr_last_scanned_at',
            'pending_count', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'place_id', 'slug', 'public_url', 'qr_redirect_url',
            'qr_url', 'qr_scan_count', 'qr_last_scanned_at',
            'pending_count', 'created_at', 'updated_at',
        ]

    def get_public_url(self, obj):
        return build_store_public_url(obj)

    def get_qr_redirect_url(self, obj):
        request = self.context.get('request')
        return build_qr_redirect_url(get_store_qr(obj), request=request)

    def get_qr_url(self, obj):
        query = urlencode({'size': '200x200', 'data': self.get_qr_redirect_url(obj)})
        return f'https://api.qrserver.com/v1/create-qr-code/?{query}'

    def get_qr_scan_count(self, obj):
        return get_store_qr(obj).scan_count

    def get_qr_last_scanned_at(self, obj):
        return get_store_qr(obj).last_scanned_at

    def get_pending_count(self, obj: Store) -> int:
        return obj.records.filter(status='pending').count()


class PublicPlaceSerializer(serializers.ModelSerializer):
    """
    공개 매장 메타.

    응답 키 컨벤션:
    - snake_case (백엔드 ↔ 클라이언트 계약 일관성)
    - status는 대문자 (ACTIVE/INACTIVE)
    - place_id는 uuid 문자열 (정수 PK 미노출)
    - grid/bbox/center가 비어있으면 null 반환
    """
    place_id = serializers.UUIDField(source='uuid', read_only=True)
    status = serializers.SerializerMethodField()
    center = serializers.SerializerMethodField()
    bbox = serializers.SerializerMethodField()
    grid = serializers.SerializerMethodField()
    marker = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = ['place_id', 'slug', 'name', 'status', 'center', 'bbox', 'grid', 'marker']

    def get_marker(self, obj: Store):
        # ARCore 클라이언트는 marker_image 만 있으면 image-tracking 가능.
        # marker_targets(.mind)는 MindAR 잔재라 없어도 marker 객체를 반환한다.
        if not obj.marker_image:
            return None
        request = self.context.get('request')
        img_url = obj.marker_image.url
        if request is not None:
            img_url = request.build_absolute_uri(img_url)
        if obj.marker_targets:
            tgt_url = obj.marker_targets.url
            if request is not None:
                tgt_url = request.build_absolute_uri(tgt_url)
        else:
            tgt_url = ''
        return {
            'image_url': img_url,
            'targets_url': tgt_url,
            'real_size_m': obj.marker_real_size_m,
        }

    def get_status(self, obj: Store) -> str:
        return 'ACTIVE' if obj.is_active else 'INACTIVE'

    def get_center(self, obj: Store):
        if obj.center_lat is None or obj.center_lng is None:
            return None
        return {'lat': obj.center_lat, 'lng': obj.center_lng}

    def get_bbox(self, obj: Store):
        if obj.bbox_min_lat is None:
            return None
        return {
            'min_lat': obj.bbox_min_lat,
            'max_lat': obj.bbox_max_lat,
            'min_lng': obj.bbox_min_lng,
            'max_lng': obj.bbox_max_lng,
        }

    def get_grid(self, obj: Store):
        if not obj.has_grid:
            return None
        return {
            'origin_lat': obj.grid_origin_lat,
            'origin_lng': obj.grid_origin_lng,
            'cell_size_m': obj.grid_cell_size_m,
            'm_per_deg_lat': obj.m_per_deg_lat,
            'm_per_deg_lng': obj.m_per_deg_lng,
        }


# ─────────────────────────────────────────────────
# StoreAnchor — 점주가 배치하는 AR 콘텐츠
# ─────────────────────────────────────────────────


class StoreAnchorSerializer(serializers.ModelSerializer):
    """
    StoreAnchor 공통 시리얼라이저 (owner/public 모두 사용).
    좌표계는 Record.anchor_x/y/z와 동일: 매장 마커 origin 기준 상대 미터.
    """
    id = serializers.UUIDField(source='uuid', read_only=True)
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = StoreAnchor
        fields = [
            'id', 'anchor_type', 'title', 'body', 'image', 'image_url',
            'anchor_x', 'anchor_y', 'anchor_z',
            'rotation_y', 'scale',
            'sort_order', 'is_active',
            'created_at', 'updated_at',
        ]
        read_only_fields = ['id', 'image_url', 'created_at', 'updated_at']
        extra_kwargs = {
            'image': {'write_only': True, 'required': False, 'allow_null': True},
        }

    def get_image_url(self, obj: StoreAnchor):
        if not obj.image:
            return None
        request = self.context.get('request')
        url = obj.image.url
        return request.build_absolute_uri(url) if request is not None else url


# ─────────────────────────────────────────────────
# Owner용 QR 조회
# ─────────────────────────────────────────────────


class OwnerStoreQRSerializer(serializers.Serializer):
    """
    점주가 매장 QR 상태를 조회할 때 사용.
    qr_image_url은 외부 QR 이미지 생성 서비스(api.qrserver.com)로 URL만 반환한다
    — StoreSerializer/OwnerStoreDetailSerializer와 동일한 방식(신규 의존성 없음).
    """
    token = serializers.UUIDField()
    qr_image_url = serializers.URLField()
    landing_url = serializers.URLField()
    scan_count = serializers.IntegerField()
    last_scanned_at = serializers.DateTimeField(allow_null=True)
    is_active = serializers.BooleanField()
