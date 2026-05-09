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

    message = '접근 권한이 없습니다.'

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, 'user_type', None) == 'owner'
        )


class IsStoreOwner(permissions.BasePermission):
    """
    오브젝트 레벨: Store.owner == request.user 인지 확인.
    has_permission 은 항상 True — has_object_permission 에서만 실질 검사.
    """

    message = '이 매장에 대한 접근 권한이 없습니다.'

    def has_object_permission(self, request, view, obj) -> bool:
        # obj 가 Store 인스턴스; owner_id 비교로 DB hit 없이 처리
        return obj.owner_id == request.user.pk


class IsRecordStoreOwner(permissions.BasePermission):
    """
    오브젝트 레벨: Record.store.owner == request.user 인지 확인.
    get_queryset 스코핑(→ 404)에 더해 명시적 403 레이어를 추가한다.
    """

    message = '이 기록에 대한 접근 권한이 없습니다.'

    def has_object_permission(self, request, view, obj) -> bool:
        # store__owner_id 는 select_related('store') 시 추가 쿼리 없음
        return obj.store.owner_id == request.user.pk
