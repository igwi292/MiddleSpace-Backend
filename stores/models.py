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

    # === AR 마커 (실내 placement origin) ===
    # 매장 입구/벽에 부착된 고정 이미지. 카메라가 이 마커를 인식해 origin(0,0,0)을 잡음.
    marker_image = models.ImageField(
        upload_to='stores/markers/', blank=True, verbose_name='AR 마커 이미지',
    )
    # MindAR가 사용하는 사전 컴파일된 .mind 파일. 클라이언트가 다운받아 image-tracking에 사용.
    marker_targets = models.FileField(
        upload_to='stores/markers/', blank=True, verbose_name='AR 마커 타겟(.mind)',
    )
    # 마커 실물의 가로 길이(미터). MindAR scale → 실측 미터 변환에 사용.
    marker_real_size_m = models.FloatField(
        default=0.1, verbose_name='AR 마커 실측 가로(m)',
    )

    # === GPS / 그리드 메타 (WebXR 클라이언트에 전달) ===
    # 매장 중심 — 좌표가 있으면 m_per_deg_*가 save()에서 자동 채워짐
    center_lat = models.FloatField(null=True, blank=True, verbose_name='중심 위도')
    center_lng = models.FloatField(null=True, blank=True, verbose_name='중심 경도')

    # 메모 작성 가능 범위 (이 안에서만 좌표 허용)
    bbox_min_lat = models.FloatField(null=True, blank=True, verbose_name='bbox 최소 위도')
    bbox_max_lat = models.FloatField(null=True, blank=True, verbose_name='bbox 최대 위도')
    bbox_min_lng = models.FloatField(null=True, blank=True, verbose_name='bbox 최소 경도')
    bbox_max_lng = models.FloatField(null=True, blank=True, verbose_name='bbox 최대 경도')

    # 그리드 (0,0) 기준점 — 미입력 시 save()에서 bbox.min으로 자동 설정
    grid_origin_lat = models.FloatField(null=True, blank=True, verbose_name='그리드 원점 위도')
    grid_origin_lng = models.FloatField(null=True, blank=True, verbose_name='그리드 원점 경도')

    # 셀 한 변 (m). 10m이 기본값.
    grid_cell_size_m = models.PositiveSmallIntegerField(default=10, verbose_name='셀 크기(m)')

    # WGS84 1도당 미터 — center_lat 기준으로 save()에서 자동 채움
    m_per_deg_lat = models.FloatField(null=True, blank=True, verbose_name='1도당 미터(위)')
    m_per_deg_lng = models.FloatField(null=True, blank=True, verbose_name='1도당 미터(경)')

    class Meta:
        verbose_name = '매장'
        verbose_name_plural = '매장'
        indexes = [
            models.Index(fields=['owner'], name='idx_store_owner'),                      # 사장님별 매장 조회
            models.Index(fields=['is_active', 'created_at'], name='idx_store_active_created'),  # 활성 매장 목록
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        """
        slug가 비어있으면 매장명+uuid 기반으로 자동 생성.
        center_lat 입력 시 m_per_deg_*를 WGS84 근사식으로 자동 채움.
        grid_origin이 비어있고 bbox가 있으면 bbox.min으로 자동 설정.
        수동 오버라이드 가능: 해당 필드를 명시적으로 채워서 save하면 그 값 유지.
        """
        if not self.slug:
            uuid_prefix = str(self.uuid).replace('-', '')[:8]
            name_slug = slugify(self.name, allow_unicode=True)[:40]
            self.slug = f'{name_slug}-{uuid_prefix}' if name_slug else uuid_prefix

        if self.center_lat is not None and self.m_per_deg_lat is None:
            from common.grid import meters_per_deg
            m_lat, m_lng = meters_per_deg(self.center_lat)
            self.m_per_deg_lat = m_lat
            self.m_per_deg_lng = m_lng

        if self.grid_origin_lat is None and self.bbox_min_lat is not None:
            self.grid_origin_lat = self.bbox_min_lat
        if self.grid_origin_lng is None and self.bbox_min_lng is not None:
            self.grid_origin_lng = self.bbox_min_lng

        super().save(*args, **kwargs)

    @property
    def has_grid(self) -> bool:
        """이 매장이 GPS 메모를 받을 수 있는지 (필수 메타가 모두 설정됐는지)."""
        return all(
            v is not None
            for v in (
                self.grid_origin_lat,
                self.grid_origin_lng,
                self.m_per_deg_lat,
                self.m_per_deg_lng,
            )
        )


class StoreQRCode(TimeStampedModel):
    """매장별 동적 QR 토큰과 누적 스캔 상태."""

    store = models.OneToOneField(
        Store,
        on_delete=models.CASCADE,
        related_name='qr_code',
        verbose_name='매장',
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    is_active = models.BooleanField(default=True, verbose_name='활성')
    scan_count = models.PositiveIntegerField(default=0, verbose_name='스캔 수')
    last_scanned_at = models.DateTimeField(null=True, blank=True, verbose_name='마지막 스캔 일시')

    class Meta:
        verbose_name = '매장 QR'
        verbose_name_plural = '매장 QR'
        indexes = [
            models.Index(fields=['token', 'is_active'], name='idx_storeqr_token_active'),
        ]

    def __str__(self):
        return f'QR for {self.store}'


class StoreQRCodeScan(TimeStampedModel):
    """동적 QR 스캔 로그. IP는 원문 저장 없이 해시만 보관한다."""

    qr = models.ForeignKey(
        StoreQRCode,
        on_delete=models.CASCADE,
        related_name='scans',
        verbose_name='QR',
    )
    ip_hash = models.CharField(max_length=64, blank=True, verbose_name='IP 해시')
    user_agent = models.CharField(max_length=255, blank=True, verbose_name='User-Agent')

    class Meta:
        verbose_name = '매장 QR 스캔'
        verbose_name_plural = '매장 QR 스캔'
        ordering = ['-created_at']
        indexes = [
            models.Index(fields=['qr', '-created_at'], name='idx_qrscan_qr_recent'),
        ]

    def __str__(self):
        return f'scan#{self.pk} for qr#{self.qr_id}'


class StoreAnchor(TimeStampedModel):
    """
    점주가 매장의 AR 공간에 직접 배치하는 콘텐츠 앵커.
    좌표계는 Record.anchor_x/y/z와 동일 — Store의 MindAR 마커 origin 기준 상대 미터.
    방명록과 같은 좌표 공간에 공존해서 렌더링된다.
    """

    class AnchorType(models.TextChoices):
        MENU = 'menu', '메뉴판'
        COUPON = 'coupon', '쿠폰'
        NOTICE = 'notice', '공지'
        NPC = 'npc', 'NPC'
        CUSTOM = 'custom', '커스텀'

    uuid = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False,
    )
    store = models.ForeignKey(
        Store,
        on_delete=models.CASCADE,
        related_name='anchors',
        verbose_name='매장',
    )
    anchor_type = models.CharField(
        max_length=20, choices=AnchorType.choices, verbose_name='앵커 유형',
    )
    title = models.CharField(max_length=100, verbose_name='제목')
    body = models.TextField(blank=True, verbose_name='본문')
    image = models.ImageField(
        upload_to='stores/anchors/%Y/%m/',
        blank=True, null=True, verbose_name='이미지',
    )

    anchor_x = models.FloatField(verbose_name='anchor X(m)')
    anchor_y = models.FloatField(verbose_name='anchor Y(m)')
    anchor_z = models.FloatField(verbose_name='anchor Z(m)')
    rotation_y = models.FloatField(default=0, verbose_name='Y축 회전(rad)')
    scale = models.FloatField(default=1.0, verbose_name='스케일')

    sort_order = models.IntegerField(default=0, verbose_name='정렬 순서')
    is_active = models.BooleanField(default=True, verbose_name='활성')

    class Meta:
        verbose_name = '매장 앵커'
        verbose_name_plural = '매장 앵커'
        ordering = ['sort_order', '-created_at']
        indexes = [
            models.Index(fields=['store', 'is_active'], name='idx_anchor_store_active'),
        ]

    def __str__(self):
        return f'{self.store.name} - {self.get_anchor_type_display()} - {self.title}'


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
