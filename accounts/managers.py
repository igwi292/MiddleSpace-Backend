"""
accounts.managers
─────────────────
커스텀 유저 매니저. email 기반 인증을 위해 create_user / create_superuser 오버라이드.
"""

from django.contrib.auth.base_user import BaseUserManager


class CustomUserManager(BaseUserManager):
    """email을 식별자로 사용하는 커스텀 유저 매니저."""

    def create_user(self, email, password=None, **extra_fields):
        """일반 유저 생성. email 필수, password 해싱 후 저장."""
        if not email:
            raise ValueError('이메일은 필수입니다.')
        email = self.normalize_email(email)          # 도메인 소문자 정규화
        user = self.model(email=email, **extra_fields)
        user.set_password(password)                  # 비밀번호 해싱
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        """슈퍼유저 생성. is_staff·is_superuser 강제 True."""
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('user_type', 'owner')  # owner 포털 로그인 허용

        if extra_fields.get('is_staff') is not True:
            raise ValueError('슈퍼유저는 is_staff=True여야 합니다.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('슈퍼유저는 is_superuser=True여야 합니다.')

        return self.create_user(email, password, **extra_fields)
