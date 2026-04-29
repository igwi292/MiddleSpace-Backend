"""
stores.admin
────────────
매장(Store)과 전시 공간(DisplaySpace) 어드민 설정.
Store 편집 화면에서 DisplaySpace를 인라인으로 관리할 수 있다.
"""

from django.contrib import admin

from stores.models import Store, DisplaySpace


class DisplaySpaceInline(admin.TabularInline):
    """Store 어드민에서 전시 공간을 인라인으로 추가/편집."""
    model = DisplaySpace
    extra = 0  # 빈 폼 없이 시작 (+ 버튼으로 추가)
    fields = ('name', 'sort_order', 'is_active')


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    """매장 어드민. slug는 name 기반 자동 생성."""
    list_display = ('name', 'slug', 'owner', 'theme', 'require_approval', 'is_active', 'created_at')
    list_filter = ('is_active', 'theme', 'require_approval')
    search_fields = ('name', 'slug', 'owner__email')
    readonly_fields = ('uuid', 'created_at', 'updated_at')
    prepopulated_fields = {'slug': ('name',)}  # name 입력 시 slug 자동 생성
    inlines = [DisplaySpaceInline]


@admin.register(DisplaySpace)
class DisplaySpaceAdmin(admin.ModelAdmin):
    """전시 공간 어드민."""
    list_display = ('name', 'store', 'sort_order', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'store__name')
    readonly_fields = ('uuid', 'created_at', 'updated_at')
