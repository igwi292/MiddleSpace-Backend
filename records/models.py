"""
records.models
──────────────
방문자가 매장에 남기는 기록(Record) 모델.
- 소프트 삭제 패턴 (is_deleted + deleted_at)
- 매장의 require_approval 설정에 따라 status 자동 결정
- 3D 좌표(position_x/y/z)와 스타일 데이터(style_data) 포함
"""

import uuid

from django.conf import settings
from django.db import models

from common.models import TimeStampedModel
from records.managers import RecordManager, RecordQuerySet


class Record(TimeStampedModel):
    """
    기록 모델.
    방문자가 매장에 남기는 메시지. 전시 공간에 배치될 수 있다.

    매니저:
    - objects : 소프트 삭제 제외 (기본)
    - all_objects : 삭제된 것 포함 전체 조회
    """

    class Status(models.TextChoices):
        PENDING = 'pending', '대기'      # 승인 대기
        APPROVED = 'approved', '승인'    # 노출 중
        REJECTED = 'rejected', '거절'    # 사장님이 거절
        HIDDEN = 'hidden', '숨김'        # 일시 숨김

    # === 식별 ===
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    # === 관계 ===
    store = models.ForeignKey(
        'stores.Store',
        on_delete=models.CASCADE,          # 매장 삭제 시 기록도 삭제
        related_name='records',
        verbose_name='매장',
    )
    display_space = models.ForeignKey(
        'stores.DisplaySpace',
        on_delete=models.SET_NULL,         # 공간 삭제 시 기록은 유지 (공간 참조만 해제)
        null=True,
        blank=True,
        related_name='records',
        verbose_name='전시 공간',
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,         # 유저 삭제 시 기록은 유지 (작성자 참조만 해제)
        null=True,
        blank=True,
        related_name='records',
        verbose_name='작성자',
    )
    author_nickname = models.CharField(
        max_length=30, blank=True, verbose_name='작성자 닉네임',  # 닉네임 스냅샷 (유저 탈퇴 후에도 표시용)
    )
    visitor_name = models.CharField(max_length=50, blank=True, verbose_name='방문자 이름')

    # === 콘텐츠 ===
    content = models.TextField(max_length=500, verbose_name='내용')
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name='상태',
    )

    # === 소프트 삭제 ===
    is_deleted = models.BooleanField(default=False, verbose_name='삭제 여부')
    deleted_at = models.DateTimeField(null=True, blank=True, verbose_name='삭제 일시')

    # === 3D 위치 (프론트 렌더링용) ===
    position_x = models.FloatField(default=0.0, verbose_name='X 좌표')
    position_y = models.FloatField(default=0.0, verbose_name='Y 좌표')
    position_z = models.FloatField(default=0.0, verbose_name='Z 좌표')

    # === 스타일 (프론트 커스텀 렌더링 데이터) ===
    style_data = models.JSONField(default=dict, blank=True, verbose_name='스타일 데이터')

    # 기본 매니저: 소프트 삭제 제외
    objects = RecordManager()
    # 삭제 포함 전체 조회용 매니저
    all_objects = RecordQuerySet.as_manager()

    class Meta:
        verbose_name = '기록'
        verbose_name_plural = '기록'
        indexes = [
            models.Index(
                fields=['store', 'status', 'is_deleted'],
                name='idx_record_store_status',      # 기록 조회 핫 패스
            ),
            models.Index(
                fields=['store', 'display_space', 'status'],
                name='idx_record_space_status',      # 공간별 기록 조회
            ),
            models.Index(
                fields=['store', '-created_at'],
                name='idx_record_store_recent',      # 최근 기록 정렬
            ),
        ]

    def __str__(self):
        return f'[{self.get_status_display()}] {self.content[:30]}'

    def save(self, *args, **kwargs):
        """
        신규 생성(adding) 시 매장의 require_approval 설정에 따라 status 자동 결정.
        - require_approval=True → pending (승인 대기)
        - require_approval=False → approved (즉시 노출)
        """
        if self._state.adding:
            if self.store.require_approval:
                self.status = self.Status.PENDING
            else:
                self.status = self.Status.APPROVED
        super().save(*args, **kwargs)
