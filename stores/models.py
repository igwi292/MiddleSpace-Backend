"""
stores.models
─────────────
매장(Store)과 전시 공간(DisplaySpace) 모델.
- Store : 사장님이 소유하는 매장. QR 링크용 slug 포함.
- DisplaySpace : 매장 내 개별 전시 공간. 기록(Record)이 배치되는 단위.
"""

import uuid

from django.conf import settings
from django.db import models
from django.utils.text import slugify

from common.models import TimeStampedModel


class Store(TimeStampedModel):
    """
    매장 모델.
    slug로 QR/공유 링크 생성 (/s/{slug}).
    owner는 user_type='owner'인 유저만 가능 (limit_choices_to).
    """

    class Theme(models.TextChoices):
        DEFAULT = 'default', '기본'
        WARM = 'warm', '따뜻한'
        COOL = 'cool', '시원한'
        VINTAGE = 'vintage', '빈티지'
        MODERN = 'modern', '모던'

    # === 식별 ===
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # API 외부 노출용
    slug = models.SlugField(max_length=50, unique=True, verbose_name='슬러그')  # QR 스캔 핫 패스

    # === 관계 ===
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='stores',
        limit_choices_to={'user_type': 'owner'},  # 사장님만 매장 소유 가능
        verbose_name='사장님',
    )

    # === 기본 정보 ===
    name = models.CharField(max_length=100, verbose_name='매장명')
    business_number = models.CharField(max_length=20, blank=True, verbose_name='사업자번호')
    description = models.TextField(blank=True, verbose_name='설명')
    location = models.CharField(max_length=200, blank=True, verbose_name='위치')

    # === 이미지 ===
    representative_image = models.ImageField(
        upload_to='stores/images/', blank=True, verbose_name='대표 이미지',
    )
    fallback_image = models.ImageField(
        upload_to='stores/fallbacks/', blank=True, verbose_name='폴백 이미지',  # 대표 이미지 없을 때 사용
    )

    # === 설정 ===
    theme = models.CharField(
        max_length=30,
        choices=Theme.choices,
        default=Theme.DEFAULT,
        verbose_name='테마',
    )
    require_approval = models.BooleanField(default=True, verbose_name='승인 필요')  # True면 기록 등록 시 승인 필요
    is_active = models.BooleanField(default=True, verbose_name='활성')

    class Meta:
        verbose_name = '매장'
        verbose_name_plural = '매장'
        indexes = [
            models.Index(fields=['owner'], name='idx_store_owner'),                      # 사장님별 매장 조회
            models.Index(fields=['is_active', 'created_at'], name='idx_store_active_created'),  # 활성 매장 목록
        ]

    def save(self, *args, **kwargs):
        if not self.slug:
            uuid_prefix = str(self.uuid).replace('-', '')[:8]
            name_slug = slugify(self.name, allow_unicode=True)[:40]
            self.slug = f"{name_slug}-{uuid_prefix}" if name_slug else uuid_prefix
        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class DisplaySpace(TimeStampedModel):
    """
    전시 공간 모델.
    매장 내부의 개별 전시 영역. 기록(Record)이 이 공간에 배치된다.
    같은 매장 내에서 공간명은 중복 불가 (UniqueConstraint).
    """

    # === 식별 ===
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)

    # === 관계 ===
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name='display_spaces',  # store.display_spaces.all()
        verbose_name='매장',
    )

    # === 기본 정보 ===
    name = models.CharField(max_length=50, verbose_name='공간명')
    description = models.CharField(max_length=200, blank=True, verbose_name='설명')
    background_image = models.ImageField(
        upload_to='spaces/backgrounds/', blank=True, verbose_name='배경 이미지',
    )

    # === 정렬/상태 ===
    sort_order = models.PositiveSmallIntegerField(default=0, verbose_name='정렬 순서')  # 낮을수록 앞에 표시
    is_active = models.BooleanField(default=True, verbose_name='활성')

    class Meta:
        verbose_name = '전시 공간'
        verbose_name_plural = '전시 공간'
        ordering = ['sort_order', 'created_at']  # 기본 정렬: 정렬순서 → 생성일
        constraints = [
            models.UniqueConstraint(
                fields=['store', 'name'],
                name='uq_displayspace_store_name',  # 같은 매장 내 공간명 중복 방지
            ),
        ]
        indexes = [
            models.Index(fields=['store', 'is_active'], name='idx_space_store_active'),  # 매장별 활성 공간 조회
        ]

    def __str__(self):
        return f'{self.store.name} - {self.name}'
