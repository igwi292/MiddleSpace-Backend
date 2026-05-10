"""
accounts.serializers
────────────────────
인증/프로필 시리얼라이저.
"""

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password as _dj_validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from accounts.models import OwnerProfile

User = get_user_model()


class _UserSummarySerializer(serializers.ModelSerializer):
    """로그인 응답에 들어가는 최소 사용자 정보."""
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


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)
    agreed_to_terms = serializers.BooleanField(write_only=True)
    agreed_to_privacy = serializers.BooleanField(write_only=True)

    class Meta:
        model = User
        fields = ['email', 'password', 'nickname', 'phone', 'agreed_to_terms', 'agreed_to_privacy']

    def validate_agreed_to_terms(self, value):
        if not value:
            raise serializers.ValidationError('서비스 이용약관에 동의해야 합니다.')
        return value

    def validate_agreed_to_privacy(self, value):
        if not value:
            raise serializers.ValidationError('개인정보 처리방침에 동의해야 합니다.')
        return value

    def create(self, validated_data):
        from django.utils import timezone
        validated_data.pop('agreed_to_terms')
        validated_data.pop('agreed_to_privacy')
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.agreed_to_terms = True
        user.agreed_to_privacy = True
        user.agreed_at = timezone.now()
        user.save()
        return user


class OwnerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerProfile
        fields = ['business_name', 'business_registration_number']


class UserSerializer(serializers.ModelSerializer):
    uuid = serializers.UUIDField(read_only=True)
    owner_profile = OwnerProfileSerializer(read_only=True)
    business_name = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            'uuid', 'email', 'nickname', 'phone', 'user_type',
            'email_verified',
            'agreed_to_terms', 'agreed_to_privacy', 'agreed_at',
            'owner_profile', 'business_name', 'date_joined',
        ]
        read_only_fields = [
            'uuid', 'email', 'user_type', 'email_verified', 'agreed_at',
            'owner_profile', 'business_name', 'date_joined',
        ]

    def get_business_name(self, obj):
        profile = getattr(obj, 'owner_profile', None)
        return profile.business_name if profile else None


class OwnerProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerProfile
        fields = ['business_name', 'business_registration_number']


# ─── Phase 4: 비밀번호 변경/재설정 + 이메일 인증 ─────────────────────────────


def _validate_new_password(value: str) -> str:
    """Django AUTH_PASSWORD_VALIDATORS 로 비밀번호 강도를 검증한다."""
    try:
        _dj_validate_password(value)
    except DjangoValidationError as exc:
        raise serializers.ValidationError(list(exc.messages))
    return value


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_new_password(self, value):
        return _validate_new_password(value)


class PasswordResetRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()


class EmailVerificationRequestSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False)


class PasswordResetConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_new_password(self, value):
        return _validate_new_password(value)


class EmailVerificationConfirmSerializer(serializers.Serializer):
    token = serializers.CharField()
