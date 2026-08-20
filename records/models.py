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

    class StickerType(models.TextChoices):
        NONE = 'NONE', '없음'
        HEART = 'HEART', '하트'
        STAR = 'STAR', '별'
        THUMBS_UP = 'THUMBS_UP', '좋아요'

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

    # === 3D 위치 (프론트 렌더링용 — 비-GPS 사용처 보존) ===
    position_x = models.FloatField(default=0.0, verbose_name='X 좌표')
    position_y = models.FloatField(default=0.0, verbose_name='Y 좌표')
    position_z = models.FloatField(default=0.0, verbose_name='Z 좌표')

    # === GPS / 그리드 (WebXR 메모 전용) ===
    latitude = models.FloatField(null=True, blank=True, verbose_name='위도')
    longitude = models.FloatField(null=True, blank=True, verbose_name='경도')
    grid_x = models.IntegerField(null=True, blank=True, verbose_name='그리드 X')
    grid_y = models.IntegerField(null=True, blank=True, verbose_name='그리드 Y')

    # === AR anchor (마커 origin 기준 미터 좌표) ===
    # 매장 마커를 카메라가 인식한 시점을 origin(0,0,0)으로 했을 때의 상대 좌표.
    # GPS와 독립적으로 동작 — 둘 중 하나만 있어도 메모 표시 가능.
    anchor_x = models.FloatField(null=True, blank=True, verbose_name='anchor X(m)')
    anchor_y = models.FloatField(null=True, blank=True, verbose_name='anchor Y(m)')
    anchor_z = models.FloatField(null=True, blank=True, verbose_name='anchor Z(m)')

    # === 스티커 ===
    sticker_type = models.CharField(
        max_length=20,
        choices=StickerType.choices,
        default=StickerType.NONE,
        blank=True,
        verbose_name='스티커',
    )

    # === 스타일 (프론트 커스텀 렌더링 데이터) ===
    style_data = models.JSONField(default=dict, blank=True, verbose_name='스타일 데이터')

    # === AI 분석 결과 (외부 AI 서버가 PATCH로 채움) ===
    ai_keywords = models.JSONField(null=True, blank=True, verbose_name='AI 키워드')
    ai_sentiment = models.CharField(
        max_length=16, null=True, blank=True, verbose_name='AI 감정',
    )
    ai_summary = models.TextField(blank=True, verbose_name='AI 요약')
    ai_analyzed_at = models.DateTimeField(
        null=True, blank=True, verbose_name='AI 분석 시각',
    )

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
            models.Index(
                fields=['store', 'grid_x', 'grid_y'],
                name='idx_record_store_grid',        # 셀 단위 조회 핫 패스
            ),
            models.Index(
                fields=['store', 'latitude', 'longitude'],
                name='idx_record_store_geo',         # 반경 조회 폴백
            ),
        ]

    def __str__(self):
        return f'[{self.get_status_display()}] {self.content[:30]}'

    def save(self, *args, **kwargs):
        """
        신규 생성(adding) 시 매장의 require_approval 설정에 따라 status 자동 결정.
        - require_approval=True → pending (승인 대기)
        - require_approval=False → approved (즉시 노출)

        latitude/longitude가 있으면 매장 grid 메타로 grid_x/y 자동 산출.
        매장에 grid 메타가 없으면 lat/lng만 저장하고 grid_x/y는 NULL.
        """
        if self._state.adding:
            if self.store.require_approval:
                self.status = self.Status.PENDING
            else:
                self.status = self.Status.APPROVED

        # GPS 좌표 → 셀 자동 매핑
        if (
            self.latitude is not None
            and self.longitude is not None
            and self.grid_x is None
            and self.store.has_grid
        ):
            from common.grid import to_cell
            gx, gy = to_cell(self.store, self.latitude, self.longitude)
            self.grid_x = gx
            self.grid_y = gy

        super().save(*args, **kwargs)


# ─────────────────────────────────────────────────
# RecordImage — 메모 1개에 N장 첨부 가능
# ─────────────────────────────────────────────────


class RecordImage(TimeStampedModel):
    """
    기록에 첨부되는 이미지.
    upload_to는 일자 기반 경로. object_key는 추후 S3 전환 대비 (현재는 image.name과 동일하게 저장).
    """

    record = models.ForeignKey(
        'Record',
        on_delete=models.CASCADE,
        related_name='images',
        verbose_name='기록',
    )
    image = models.ImageField(
        upload_to='records/images/%Y/%m/',
        verbose_name='이미지',
    )
    object_key = models.CharField(
        max_length=255,
        blank=True,
        verbose_name='오브젝트 키',  # S3 전환 대비
    )
    width = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name='폭')
    height = models.PositiveSmallIntegerField(null=True, blank=True, verbose_name='높이')
    sort_order = models.PositiveSmallIntegerField(default=0, verbose_name='정렬 순서')

    class Meta:
        verbose_name = '기록 이미지'
        verbose_name_plural = '기록 이미지'
        ordering = ['sort_order', 'created_at']
        indexes = [
            models.Index(fields=['record', 'sort_order'], name='idx_recimg_record_order'),
        ]

    def __str__(self):
        return f'image#{self.pk} of record#{self.record_id}'

    def save(self, *args, **kwargs):
        """object_key가 비어있으면 image.name으로 채움 (S3 전환 시 별도 키 사용 가능)."""
        if not self.object_key and self.image:
            self.object_key = self.image.name
        super().save(*args, **kwargs)


class RecordReport(TimeStampedModel):
    """방문자가 공개 메모를 신고한 기록."""

    class ReportStatus(models.TextChoices):
        PENDING = 'pending', '확인 대기'
        RESOLVED = 'resolved', '처리 완료'
        DISMISSED = 'dismissed', '반려'

    record = models.ForeignKey(
        'Record',
        on_delete=models.CASCADE,
        related_name='reports',
        verbose_name='기록',
    )
    reason = models.CharField(max_length=200, blank=True, verbose_name='신고 사유')
    status = models.CharField(
        max_length=10,
        choices=ReportStatus.choices,
        default=ReportStatus.PENDING,
        verbose_name='처리 상태',
    )

    class Meta:
        verbose_name = '기록 신고'
        verbose_name_plural = '기록 신고'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['record', '-created_at'], name='idx_report_record_recent'),
            models.Index(fields=['status', '-created_at'], name='idx_report_status_recent'),
        ]

    def __str__(self):
        return f'report#{self.pk} for record#{self.record_id}'
