from rest_framework import serializers

from .models import Record


class RecordSerializer(serializers.ModelSerializer):
    store_uuid = serializers.UUIDField(source='store.uuid', read_only=True)
    store_name = serializers.CharField(source='store.name', read_only=True)

    class Meta:
        model = Record
        fields = [
            'uuid', 'store', 'store_uuid', 'store_name',
            'visitor_name', 'status', 'content',
            'is_deleted', 'created_at', 'updated_at',
        ]
        read_only_fields = ['uuid', 'store_uuid', 'store_name', 'is_deleted', 'created_at', 'updated_at']


class RecordStatusUpdateSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=['pending', 'approved', 'rejected', 'hidden', 'deleted']
    )
