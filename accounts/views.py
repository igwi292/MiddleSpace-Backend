"""
accounts.views
──────────────
인증 / 프로필 뷰.
"""

from rest_framework import permissions
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView

from accounts.serializers import MeSerializer, OwnerLoginSerializer


class OwnerLoginView(TokenObtainPairView):
    """
    POST /api/v1/owner/auth/login
    body: { "email": "...", "password": "..." }
    response: { "access": "...", "refresh": "...", "user": { ... } }

    owner 계정 외에는 400.
    """
    serializer_class = OwnerLoginSerializer


class MeView(APIView):
    """
    GET /api/v1/owner/me
    Authorization: Bearer <access_token>
    response: 사용자 프로필
    """
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        serializer = MeSerializer(request.user)
        return Response(serializer.data)
