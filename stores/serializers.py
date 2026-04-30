from rest_framework import serializers

from .models import Store


class StoreSerializer(serializers.ModelSerializer):
    qr_url = serializers.SerializerMethodField()

    class Meta:
        model = Store
        fields = [
            'uuid', 'name', 'slug', 'business_number',
            'description', 'location', 'theme',
            'require_approval', 'is_active',
            'qr_url', 'created_at', 'updated_at',
        ]
        read_only_fields = ['uuid', 'slug', 'qr_url', 'created_at', 'updated_at']

    def get_qr_url(self, obj):
        return f'https://api.qrserver.com/v1/create-qr-code/?size=200x200&data=https://bokbuk.app/s/{obj.slug}'
