"""
accounts.views
──────────────
인증 / 프로필 / 대시보드 뷰.
"""

from django.utils import timezone
from rest_framework import generics, permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.models import OwnerProfile
from accounts.serializers import (
    OwnerLoginSerializer,
    OwnerProfileUpdateSerializer,
    RegisterSerializer,
    UserSerializer,
)
from records.models import Record
from stores.models import Store


class OwnerLoginView(TokenObtainPairView):
    """
    POST /api/v1/owner/auth/login
    body: { "email": "...", "password": "..." }
    response: { "access": "...", "refresh": "...", "user": { ... } }

    owner 계정 외에는 400.
    """
    serializer_class = OwnerLoginSerializer


class RegisterView(generics.CreateAPIView):
    serializer_class = RegisterSerializer
    permission_classes = [permissions.AllowAny]

    def perform_create(self, serializer):
        serializer.save(user_type='owner')


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        return self.request.user


class OwnerProfileView(generics.RetrieveUpdateAPIView):
    serializer_class = OwnerProfileUpdateSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_object(self):
        profile, _ = OwnerProfile.objects.get_or_create(user=self.request.user)
        return profile


class DashboardStatsView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        user = request.user
        now = timezone.now()
        month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

        stores_qs = Store.objects.filter(owner=user)
        records_qs = Record.objects.filter(store__owner=user)

        return Response({
            'total_stores': stores_qs.count(),
            'active_stores': stores_qs.filter(is_active=True).count(),
            'total_records': records_qs.count(),
            'pending_records': records_qs.filter(status='pending').count(),
            'monthly_new_stores': stores_qs.filter(created_at__gte=month_start).count(),
            'monthly_new_records': records_qs.filter(created_at__gte=month_start).count(),
        })
