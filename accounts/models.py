"""
accounts.models
───────────────
사용자 인증 관련 모델.
- User : AbstractBaseUser 기반 커스텀 유저 (email 로그인)
- OwnerProfile : 사장님(owner) 전용 추가 프로필 (1:1)
"""

import uuid

from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
from django.db import models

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
