"""
accounts.models
───────────────
사용자 인증 관련 모델.
- User                   : AbstractBaseUser 기반 커스텀 유저 (email 로그인)
- OwnerProfile           : 사장님(owner) 전용 추가 프로필 (1:1)
- AuthSession            : Refresh token 세션 추적 (Rotation + Reuse Detection)
- EmailVerificationToken : 이메일 인증 일회용 토큰
- PasswordResetToken     : 비밀번호 재설정 일회용 토큰
- AuthEvent              : 인증 이벤트 감사 로그 (6.2항)
"""

import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models
from django.utils import timezone

from accounts.managers import CustomUserManager


class User(AbstractBaseUser, PermissionsMixin):
    """
    커스텀 유저 모델.
    - username 필드 없음, email이 USERNAME_FIELD
    - user_type으로 사장님(owner) / 방문자(visitor) 구분
    """

    class UserType(models.TextChoices):
        OWNER = 'owner', '사장님'
        VISITOR = 'visitor', '방문자'

    # === 식별 ===
    uuid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)  # API 외부 노출용 식별자
    email = models.EmailField(unique=True, verbose_name='이메일')              # 로그인 식별자 (USERNAME_FIELD)

    # === 프로필 ===
    user_type = models.CharField(
        max_length=10,
        choices=UserType.choices,
        verbose_name='유저 유형',
    )
    nickname = models.CharField(max_length=30, blank=True, verbose_name='닉네임')
    phone = models.CharField(max_length=20, blank=True, verbose_name='전화번호')

    # === 상태/권한 ===
    is_active = models.BooleanField(default=True)   # False이면 로그인 차단
    is_staff = models.BooleanField(default=False)    # True이면 Django Admin 접근 가능

    # === 이메일 인증 ===
    email_verified = models.BooleanField(default=False, verbose_name='이메일 인증 여부')

    # === 약관 동의 ===
    agreed_to_terms = models.BooleanField(default=False, verbose_name='이용약관 동의')
    agreed_to_privacy = models.BooleanField(default=False, verbose_name='개인정보 동의')
    agreed_at = models.DateTimeField(null=True, blank=True, verbose_name='동의 일시')

    # === 시간 ===
    date_joined = models.DateTimeField(auto_now_add=True, verbose_name='가입일')

    objects = CustomUserManager()

    USERNAME_FIELD = 'email'    # 로그인 시 사용할 필드
    REQUIRED_FIELDS = []        # createsuperuser 시 추가 입력 필드 (email·password 제외)

    class Meta:
        verbose_name = '유저'
        verbose_name_plural = '유저'
        indexes = [
            models.Index(fields=['user_type'], name='idx_user_type'),  # 유저 유형별 필터링
        ]

    def __str__(self):
        return self.email


class OwnerProfile(models.Model):
    """
    사장님 전용 프로필.
    User 생성 시 user_type='owner'이면 signal로 자동 생성된다.
    """
    user = models.OneToOneField(
        User,
        on_delete=models.CASCADE,
        related_name='owner_profile',  # user.owner_profile 로 접근
        verbose_name='유저',
    )
    business_name = models.CharField(
        max_length=100, blank=True, verbose_name='상호명',
    )
    business_registration_number = models.CharField(
        max_length=20, blank=True, verbose_name='사업자등록번호',
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = '사장님 프로필'
        verbose_name_plural = '사장님 프로필'

    def __str__(self):
        return f'{self.user.email} 프로필'


class AuthSession(models.Model):
    """
    Refresh token 발급 단위 세션.

    Rotation 흐름:
      로그인 → AuthSession(jti=A) 생성
      갱신   → AuthSession(jti=A).revoked_at=now, AuthSession(jti=B, previous_jti=A) 생성
      재갱신 → AuthSession(jti=B).revoked_at=now, AuthSession(jti=C, previous_jti=B) 생성

    Reuse Detection:
      이미 revoked_at 이 찍힌 jti 가 refresh 요청으로 들어오면
      → 해당 user 의 모든 활성 세션을 즉시 폐기
    """

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        related_name='auth_sessions',
        verbose_name='유저',
    )
    # JWT JTI (uuid4 문자열, 36자)
    jti = models.CharField(max_length=36, unique=True, db_index=True, verbose_name='JTI')
    # 이 세션을 만들 때 폐기한 직전 JTI (로그인 첫 세션은 빈 문자열)
    previous_jti = models.CharField(max_length=36, blank=True, default='', verbose_name='이전 JTI')

    created_at = models.DateTimeField(auto_now_add=True, verbose_name='생성일')
    last_used_at = models.DateTimeField(null=True, blank=True, verbose_name='마지막 사용일')
    expires_at = models.DateTimeField(verbose_name='만료일')
    revoked_at = models.DateTimeField(null=True, blank=True, verbose_name='폐기일')

    class Meta:
        verbose_name = '인증 세션'
        verbose_name_plural = '인증 세션'
        indexes = [
            # 특정 유저의 활성 세션 목록 조회 (logout-all 등)
            models.Index(fields=['user', 'revoked_at'], name='idx_authsession_user_revoked'),
        ]

    def __str__(self):
        state = '활성' if self.is_active else '폐기'
        return f'{self.user.email} | {self.jti[:8]}… [{state}]'

    @property
    def is_active(self) -> bool:
        return self.revoked_at is None and self.expires_at > timezone.now()


# ─── 일회용 토큰 공통 베이스 ─────────────────────────────────────────────────


class _TokenBase(models.Model):
    """
    비밀번호 재설정 / 이메일 인증에 사용하는 일회용 토큰 공통 베이스.

    보안 설계:
    - 원본 토큰(raw)은 DB에 저장하지 않는다.
    - SHA-256(raw) 해시값만 저장 → DB 탈취 시 원본 토큰 역산 불가.
    - 토큰 1회 사용 후 used_at 마킹 (재사용 불가).
    """

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.CASCADE,
        verbose_name='유저',
    )
    token_hash = models.CharField(
        max_length=64, unique=True, db_index=True, verbose_name='토큰 해시(SHA-256)',
    )
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='생성일')
    expires_at = models.DateTimeField(verbose_name='만료일')
    used_at = models.DateTimeField(null=True, blank=True, verbose_name='사용일')

    class Meta:
        abstract = True

    @property
    def is_valid(self) -> bool:
        return self.used_at is None and self.expires_at > timezone.now()


class EmailVerificationToken(_TokenBase):
    """이메일 인증 토큰. 유효시간 24시간."""

    class Meta:
        verbose_name = '이메일 인증 토큰'
        verbose_name_plural = '이메일 인증 토큰'
        indexes = [
            models.Index(fields=['user', 'used_at'], name='idx_emailtoken_user_used'),
        ]

    def __str__(self):
        return f'{self.user.email} 이메일 인증 [{self.token_hash[:8]}…]'


class PasswordResetToken(_TokenBase):
    """비밀번호 재설정 토큰. 유효시간 1시간."""

    class Meta:
        verbose_name = '비밀번호 재설정 토큰'
        verbose_name_plural = '비밀번호 재설정 토큰'
        indexes = [
            models.Index(fields=['user', 'used_at'], name='idx_resettoken_user_used'),
        ]

    def __str__(self):
        return f'{self.user.email} 비밀번호 재설정 [{self.token_hash[:8]}…]'


# ─── 감사 로그 ────────────────────────────────────────────────────────────────


class AuthEvent(models.Model):
    """
    인증 이벤트 감사 로그 (기획서 6.2항).

    - 보안 분석/이상 탐지를 위한 불변 로그. 삭제·수정하지 않는다.
    - user=None: 이메일 미존재 로그인 실패처럼 유저를 특정할 수 없는 경우.
    - extra: 이벤트별 추가 컨텍스트 (e.g. revoked_sessions 수).
    """

    class EventType(models.TextChoices):
        LOGIN_OK         = 'login_ok',         '로그인 성공'
        LOGIN_FAIL       = 'login_fail',       '로그인 실패'
        LOGOUT           = 'logout',           '로그아웃'
        LOGOUT_ALL       = 'logout_all',       '전체 로그아웃'
        TOKEN_REFRESH    = 'token_refresh',    '토큰 갱신'
        REUSE_DETECTED   = 'reuse_detected',   'Reuse Detection 발동'
        PASSWORD_CHANGED = 'password_changed', '비밀번호 변경'
        PASSWORD_RESET   = 'password_reset',   '비밀번호 재설정'
        EMAIL_VERIFIED   = 'email_verified',   '이메일 인증 완료'
        REGISTER         = 'register',         '회원가입'

    user = models.ForeignKey(
        'accounts.User',
        on_delete=models.SET_NULL,
        null=True, blank=True,
        related_name='auth_events',
        verbose_name='유저',
    )
    event_type = models.CharField(
        max_length=20,
        choices=EventType.choices,
        db_index=True,
        verbose_name='이벤트 유형',
    )
    ip_address = models.GenericIPAddressField(
        null=True, blank=True,
        verbose_name='IP 주소',
    )
    user_agent = models.CharField(max_length=256, blank=True, verbose_name='User-Agent')
    extra = models.JSONField(default=dict, blank=True, verbose_name='추가 정보')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='발생 시각')

    class Meta:
        verbose_name = '인증 이벤트'
        verbose_name_plural = '인증 이벤트'
        indexes = [
            models.Index(fields=['user', 'event_type'], name='idx_authevent_user_type'),
            models.Index(fields=['created_at'],          name='idx_authevent_created'),
        ]
        ordering = ['-created_at']

    def __str__(self):
        user_str = self.user.email if self.user_id else '(unknown)'
        return f'{self.get_event_type_display()} | {user_str} | {self.created_at:%Y-%m-%d %H:%M}'
