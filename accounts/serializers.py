"""
accounts.serializers
────────────────────
인증/프로필 시리얼라이저.
"""

from django.contrib.auth import get_user_model
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

User = get_user_model()


class _UserSummarySerializer(serializers.ModelSerializer):
    """로그인/me 응답에 들어가는 최소 사용자 정보."""
    uuid = serializers.UUIDField(read_only=True)

    class Meta:
        model = User
        fields = ['uuid', 'email', 'nickname', 'user_type']


class OwnerLoginSerializer(TokenObtainPairSerializer):
    """
    이메일 + 비밀번호 로그인. owner 계정만 토큰 발급.
    visitor 계정으로 시도하면 400.
    """

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token['user_type'] = user.user_type
        token['email'] = user.email
        return token

    def validate(self, attrs):
        data = super().validate(attrs)
        if self.user.user_type != User.UserType.OWNER:
            raise serializers.ValidationError(
                {'detail': 'owner 계정만 로그인할 수 있습니다.'},
            )
        data['user'] = _UserSummarySerializer(self.user).data
        return data


class MeSerializer(serializers.ModelSerializer):
    """GET /me 응답. owner / visitor 공통."""
    uuid = serializers.UUIDField(read_only=True)
    business_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'uuid', 'email', 'nickname', 'phone', 'user_type',
            'agreed_to_terms', 'agreed_to_privacy', 'agreed_at',
            'date_joined', 'business_name',
        ]
        read_only_fields = fields

    def get_business_name(self, obj):
        # owner인 경우에만 OwnerProfile.business_name 노출
        profile = getattr(obj, 'owner_profile', None)
        return profile.business_name if profile else None
