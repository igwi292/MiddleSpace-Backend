"""
stores.serializers
──────────────────
매장 공개/관리 API 시리얼라이저.
"""

from urllib.parse import urlencode

from rest_framework import serializers

from stores.models import Store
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
        # AR 마커 메타. .mind 타겟 파일이 있어야만 클라이언트에서 image-tracking 가능 → 둘 다 있을 때만 노출.
        if not (obj.marker_targets and obj.marker_image):
            return None
        request = self.context.get('request')
        img_url = obj.marker_image.url
        tgt_url = obj.marker_targets.url
        if request is not None:
            img_url = request.build_absolute_uri(img_url)
            tgt_url = request.build_absolute_uri(tgt_url)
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
