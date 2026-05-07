"""
records.serializers
───────────────────
방문 기록 공개/관리 API 시리얼라이저.
"""

from rest_framework import serializers

from common.grid import is_within_bbox
from records.models import Record, RecordImage


class RecordSerializer(serializers.ModelSerializer):
    """관리자용 기록 목록/상태 응답."""
    store_uuid = serializers.UUIDField(source='store.uuid', read_only=True)
    store_name = serializers.CharField(source='store.name', read_only=True)

    class Meta:
        model = Record
        fields = [
            'uuid', 'store', 'store_uuid', 'store_name',
            'visitor_name', 'author_nickname', 'status', 'content',
            'is_deleted', 'created_at', 'updated_at',
        ]
        read_only_fields = [
            'uuid', 'store_uuid', 'store_name',
            'is_deleted', 'created_at', 'updated_at',
        ]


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
      "sticker_type": "HEART",
      "images": [{ "url": "https://...", "width": 800, "height": 600 }],
      "created_at": "2026-04-29T12:34:56Z"
    }
    """
    id = serializers.UUIDField(source='uuid', read_only=True)
    grid_cell = serializers.SerializerMethodField()
    point = serializers.SerializerMethodField()
    images = serializers.SerializerMethodField()

    class Meta:
        model = Record
        fields = [
            'id',
            'grid_cell',
            'point',
            'author_nickname',
            'content',
            'sticker_type',
            'images',
            'created_at',
        ]

    def get_grid_cell(self, obj: Record) -> dict:
        return {'grid_x': obj.grid_x, 'grid_y': obj.grid_y}

    def get_point(self, obj: Record) -> dict:
        return {'lat': obj.latitude, 'lng': obj.longitude}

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
    """

    lat = serializers.FloatField()
    lng = serializers.FloatField()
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
        store = self.context.get('store')
        if store is not None and not is_within_bbox(store, attrs['lat'], attrs['lng']):
            raise serializers.ValidationError({
                'lat': '좌표가 매장 bbox 범위를 벗어났습니다.',
            })
        return attrs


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

    class Meta(PublicMemorySerializer.Meta):
        fields = PublicMemorySerializer.Meta.fields + [
            'status', 'is_deleted', 'updated_at',
        ]

    def get_status(self, obj: Record) -> str:
        return obj.status.upper() if obj.status else ''
