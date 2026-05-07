"""
accounts.permissions
────────────────────
사용자 유형별 DRF 권한 클래스.
"""

from rest_framework import permissions


class IsOwner(permissions.BasePermission):
    """
    인증된 owner 유형 사용자만 통과.
    visitor 유형 또는 비로그인 시 차단.
    """

    message = 'owner 권한이 필요합니다.'

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, 'user_type', None) == 'owner'
        )
