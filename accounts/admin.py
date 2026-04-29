"""
accounts.admin
──────────────
Django Admin에서 User, OwnerProfile 관리.
- UserAdmin: email 기반 커스텀 유저 어드민 (Django 기본 UserAdmin 상속)
- OwnerProfileAdmin: 사장님 프로필 어드민
"""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from accounts.models import User, OwnerProfile


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    """커스텀 유저 어드민. username 대신 email 사용."""
    list_display = ('email', 'user_type', 'nickname', 'is_active', 'is_staff', 'date_joined')
    list_filter = ('user_type', 'is_active', 'is_staff')
    search_fields = ('email', 'nickname', 'phone')
    readonly_fields = ('uuid', 'date_joined')
    ordering = ('-date_joined',)

    # 기존 유저 수정 화면 필드 구성
    fieldsets = (
        (None, {'fields': ('email', 'password')}),
        ('개인정보', {'fields': ('uuid', 'user_type', 'nickname', 'phone')}),
        ('약관 동의', {'fields': ('agreed_to_terms', 'agreed_to_privacy', 'agreed_at')}),
        ('권한', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('날짜', {'fields': ('date_joined', 'last_login')}),
    )

    # 새 유저 추가 화면 필드 구성
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'user_type', 'password1', 'password2'),
        }),
    )


@admin.register(OwnerProfile)
class OwnerProfileAdmin(admin.ModelAdmin):
    """사장님 프로필 어드민."""
    list_display = ('user', 'business_name', 'business_registration_number', 'created_at')
    search_fields = ('user__email', 'business_name', 'business_registration_number')
    readonly_fields = ('created_at', 'updated_at')
