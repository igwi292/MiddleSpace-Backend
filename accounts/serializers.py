from rest_framework import serializers
from django.contrib.auth import get_user_model

from .models import OwnerProfile

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ['email', 'password', 'nickname', 'phone']

    def create(self, validated_data):
        password = validated_data.pop('password')
        user = User(**validated_data)
        user.set_password(password)
        user.save()
        return user


class OwnerProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerProfile
        fields = ['business_name', 'business_registration_number']


class UserSerializer(serializers.ModelSerializer):
    owner_profile = OwnerProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = ['uuid', 'email', 'nickname', 'phone', 'user_type', 'owner_profile', 'date_joined']
        read_only_fields = ['uuid', 'email', 'date_joined']


class OwnerProfileUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = OwnerProfile
        fields = ['business_name', 'business_registration_number']
