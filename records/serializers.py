"""
records.serializers
───────────────────
방문 기록 공개/관리 API 시리얼라이저.
"""

from rest_framework import serializers

from common.grid import is_within_bbox
from records.models import Record, RecordImage, RecordReport


class RecordSerializer(serializers.ModelSerializer):
    """관리자용 기록 목록/상태 응답."""
    store_uuid = serializers.UUIDField(source='store.uuid', read_only=True)
    store_name = serializers.CharField(source='store.name', read_only=True)
    report_count = serializers.SerializerMethodField()

    class Meta:
        model = Record
        fields = [
            'uuid', 'store', 'store_uuid', 'store_name',
            'visitor_name', 'author_nickname', 'status', 'content',
            'report_count', 'is_deleted', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'uuid', 'store_uuid', 'store_name',
            'is_deleted', 'created_at', 'updated_at',
        ]

    def get_report_count(self, obj: Record) -> int:
        return getattr(obj, 'report_count', obj.reports.count())


class RecordStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=['pending', 'approved', 'rejected', 'hidden', 'deleted'],
    )


class PublicMemorySerializer(serializers.ModelSerializer):
    """
    공개 메모(=Record) 응답.

    {
      "id": "<uuid>",
      "grid_cell": { "grid_x": 12, "grid_y": 34 },
      "point": { "lat": ..., "lng": ... },
      "author_nickname": "...",
      "content": "...",
      "status": "approved",
      "sticker_type": "HEART",
      "images": [{ "url": "https://...", "width": 800, "height": 600 }],
      "created_at": "2026-04-29T12:34:56Z"
    }
    """
    id = serializers.UUIDField(source='uuid', read_only=True)
    grid_cell = serializers.SerializerMethodField()
    point = serializers.SerializerMethodField()
    anchor = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()

    class Meta:
        model = Record
        fields = [
            'id',
            'grid_cell',
            'point',
            'anchor',
            'author_nickname',
            'content',
            'status',
            'sticker_type',
            'images',
            'ai_keywords',
            'ai_sentiment',
            'created_at',
        ]

    def get_grid_cell(self, obj: Record) -> dict:
        return {'grid_x': obj.grid_x, 'grid_y': obj.grid_y}

    def get_point(self, obj: Record) -> dict:
        return {'lat': obj.latitude, 'lng': obj.longitude}

    def get_anchor(self, obj: Record):
        # AR 마커 origin 기준 좌표가 있으면 dict, 없으면 null.
        if obj.anchor_x is None or obj.anchor_y is None or obj.anchor_z is None:
            return None
        return {'x': obj.anchor_x, 'y': obj.anchor_y, 'z': obj.anchor_z}

    def get_images(self, obj: Record) -> list[dict]:
        request = self.context.get('request')
        return [self._image_payload(img, request) for img in obj.images.all()]

    @staticmethod
    def _image_payload(img: RecordImage, request) -> dict:
        url = img.image.url if img.image else ''
        if request is not None:
            url = request.build_absolute_uri(url)
        return {
            'url': url,
            'width': img.width,
            'height': img.height,
        }


MAX_IMAGES_PER_MEMORY = 10


class PublicMemoryCreateSerializer(serializers.Serializer):
    """
    공개 메모 작성 입력 검증.
    `context['store']` 필요 — bbox 검증에 사용.

    GPS 모드(lat/lng) 또는 AR anchor 모드(anchor_x/y/z) 둘 중 하나는 필수.
    둘 다 보내면 둘 다 저장 (서로 독립).
    """

    lat = serializers.FloatField(required=False)
    lng = serializers.FloatField(required=False)
    anchor_x = serializers.FloatField(required=False)
    anchor_y = serializers.FloatField(required=False)
    anchor_z = serializers.FloatField(required=False)
    author_nickname = serializers.CharField(max_length=30)
    content = serializers.CharField(max_length=500)
    sticker_type = serializers.ChoiceField(
        choices=Record.StickerType.choices,
        required=False,
        default=Record.StickerType.NONE,
    )
    image_keys = serializers.ListField(
        child=serializers.CharField(max_length=255),
        required=False,
        default=list,
        max_length=MAX_IMAGES_PER_MEMORY,
    )

    def validate(self, attrs):
        has_gps = 'lat' in attrs and 'lng' in attrs
        has_anchor = (
            'anchor_x' in attrs and 'anchor_y' in attrs and 'anchor_z' in attrs
        )
        if not (has_gps or has_anchor):
            raise serializers.ValidationError(
                'GPS 좌표(lat/lng) 또는 AR anchor 좌표(anchor_x/y/z) 중 하나는 필수입니다.',
            )
        # bbox 검증은 GPS가 있을 때만 (anchor 모드는 매장 안 placement라 불필요)
        if has_gps:
            store = self.context.get('store')
            if store is not None and not is_within_bbox(store, attrs['lat'], attrs['lng']):
                raise serializers.ValidationError({
                    'lat': '좌표가 매장 bbox 범위를 벗어났습니다.',
                })
        return attrs


class PublicMemoryReportSerializer(serializers.Serializer):
    """공개 메모 신고 입력 검증."""

    reason = serializers.CharField(
        max_length=200,
        required=False,
        allow_blank=True,
        trim_whitespace=True,
    )


ALLOWED_UPLOAD_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp'}
MAX_UPLOAD_SIZE_BYTES = 10 * 1024 * 1024  # 10MB


class PublicUploadInputSerializer(serializers.Serializer):
    """
    1-step 업로드 입력 검증.
    - file: ImageField (Pillow로 손상/위변조 자동 검증)
    - 확장자 화이트리스트 + 사이즈 캡
    """

    file = serializers.ImageField()

    def validate_file(self, value):
        import os
        ext = os.path.splitext(value.name)[1].lower()
        if ext not in ALLOWED_UPLOAD_EXTENSIONS:
            allowed = ', '.join(sorted(ALLOWED_UPLOAD_EXTENSIONS))
            raise serializers.ValidationError(
                f'허용되지 않는 형식입니다. 가능: {allowed}',
            )
        if value.size > MAX_UPLOAD_SIZE_BYTES:
            mb = MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
            raise serializers.ValidationError(
                f'파일 크기가 {mb}MB를 초과합니다.',
            )
        return value


class OwnerMemorySerializer(PublicMemorySerializer):
    """
    owner가 자기 매장 메모를 보고 관리할 때 사용.
    PublicMemorySerializer를 상속해 동일 base 형태 유지하고 status/is_deleted/updated_at 추가.
    """
    status = serializers.SerializerMethodField()
    report_count = serializers.SerializerMethodField()

    class Meta(PublicMemorySerializer.Meta):
        fields = PublicMemorySerializer.Meta.fields + [
            'status', 'report_count', 'is_deleted', 'updated_at',
        ]

    def get_status(self, obj: Record) -> str:
        return obj.status.upper() if obj.status else ''

    def get_report_count(self, obj: Record) -> int:
        return getattr(obj, 'report_count', obj.reports.count())


# ─────────────────────────────────────────────────
# 관리자(Admin) 전용 시리얼라이저
# ─────────────────────────────────────────────────


class AdminReportSerializer(serializers.ModelSerializer):
    """관리자용 신고 목록 응답."""
    record_uuid = serializers.UUIDField(source='record.uuid', read_only=True)
    record_content = serializers.CharField(source='record.content', read_only=True)
    record_status = serializers.CharField(source='record.status', read_only=True)
    record_author_nickname = serializers.CharField(source='record.author_nickname', read_only=True)
    record_store_name = serializers.CharField(source='record.store.name', read_only=True)
    record_is_deleted = serializers.BooleanField(source='record.is_deleted', read_only=True)

    class Meta:
        model = RecordReport
        fields = [
            'id',
            'status',
            'reason',
            'record_uuid',
            'record_content',
            'record_status',
            'record_author_nickname',
            'record_store_name',
            'record_is_deleted',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class AdminReportStatusUpdateSerializer(serializers.Serializer):
    """관리자 신고 처리 상태 변경 입력."""
    status = serializers.ChoiceField(choices=RecordReport.ReportStatus.choices)


# ─────────────────────────────────────────────────
# 사장님(Owner) 전용 신고 시리얼라이저
# ─────────────────────────────────────────────────


class OwnerReportSerializer(serializers.ModelSerializer):
    """사장님이 자기 매장 메모의 신고를 조회할 때 사용."""
    record_uuid = serializers.UUIDField(source='record.uuid', read_only=True)
    record_content = serializers.CharField(source='record.content', read_only=True)
    record_status = serializers.CharField(source='record.status', read_only=True)
    record_store_name = serializers.CharField(source='record.store.name', read_only=True)
    record_store_slug = serializers.CharField(source='record.store.slug', read_only=True)

    class Meta:
        model = RecordReport
        fields = [
            'id',
            'status',
            'reason',
            'record_uuid',
            'record_content',
            'record_status',
            'record_store_name',
            'record_store_slug',
            'created_at',
            'updated_at',
        ]
        read_only_fields = fields


class OwnerReportStatusUpdateSerializer(serializers.Serializer):
    """사장님 신고 처리 상태 변경 입력. pending만 resolved/dismissed로 전환 가능."""
    ALLOWED = [
        RecordReport.ReportStatus.RESOLVED,
        RecordReport.ReportStatus.DISMISSED,
    ]
    status = serializers.ChoiceField(choices=ALLOWED)


# ─────────────────────────────────────────────────
# AI 분석 결과 수신
# ─────────────────────────────────────────────────


class MemoryAnalysisUpdateSerializer(serializers.Serializer):
    """
    외부 AI 서버가 PATCH로 분석 결과를 밀어넣을 때 사용.
    3개 필드 모두 optional — 부분 갱신 허용. 저장 시점에 ai_analyzed_at 자동 갱신.
    """
    ai_keywords = serializers.ListField(
        child=serializers.CharField(max_length=50),
        required=False,
        allow_empty=True,
    )
    ai_sentiment = serializers.ChoiceField(
        choices=['positive', 'neutral', 'negative'],
        required=False,
    )
    ai_summary = serializers.CharField(
        max_length=1000, required=False, allow_blank=True,
    )

    def validate(self, attrs):
        if not attrs:
            raise serializers.ValidationError(
                'ai_keywords / ai_sentiment / ai_summary 중 최소 하나는 필요합니다.',
            )
        return attrs
