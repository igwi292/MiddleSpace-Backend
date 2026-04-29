"""
records.managers
────────────────
Record 모델의 커스텀 QuerySet과 Manager.
- RecordQuerySet : 자주 쓰는 필터 체인 메서드 (visible, pending, for_store)
- RecordManager : 기본 queryset에서 소프트 삭제된 레코드(is_deleted=True) 제외
"""

from django.db import models


class RecordQuerySet(models.QuerySet):
    """Record 전용 QuerySet. 체이닝 가능한 필터 메서드 제공."""

    def visible(self):
        """승인되고 삭제되지 않은 기록만 반환. 방문자 화면용."""
        return self.filter(is_deleted=False, status='approved')

    def pending(self):
        """승인 대기 중인 기록 반환. 사장님 승인 화면용."""
        return self.filter(is_deleted=False, status='pending')

    def for_store(self, store):
        """특정 매장의 삭제되지 않은 기록 반환."""
        return self.filter(store=store, is_deleted=False)


class RecordManager(models.Manager):
    """
    Record 기본 매니저.
    기본 queryset에서 is_deleted=False 조건을 자동 적용한다 (소프트 삭제 패턴).
    삭제된 레코드 포함 조회 시 Record.all_objects 사용.
    """

    def get_queryset(self):
        return RecordQuerySet(self.model, using=self._db).filter(is_deleted=False)

    def visible(self):
        """승인된 기록만 반환."""
        return self.get_queryset().visible()

    def pending(self):
        """승인 대기 기록 반환."""
        return self.get_queryset().pending()

    def for_store(self, store):
        """특정 매장 기록 반환."""
        return self.get_queryset().for_store(store)
