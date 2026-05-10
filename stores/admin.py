"""
stores.admin
────────────
매장(Store)과 전시 공간(DisplaySpace) 어드민 설정.
Store 편집 화면에서 DisplaySpace를 인라인으로 관리할 수 있다.
"""

from django.contrib import admin

from stores.models import DisplaySpace, Store, StoreQRCode, StoreQRCodeScan


class DisplaySpaceInline(admin.TabularInline):
    """Store 어드민에서 전시 공간을 인라인으로 추가/편집."""
    model = DisplaySpace
    extra = 0  # 빈 폼 없이 시작 (+ 버튼으로 추가)
    fields = ('name', 'sort_order', 'is_active')


@admin.register(Store)
class StoreAdmin(admin.ModelAdmin):
    """매장 어드민. slug는 name 기반 자동 생성."""
    list_display = (
        'name', 'slug', 'owner', 'theme', 'require_approval',
        'has_grid', 'is_active', 'created_at',
    )
    list_filter = ('is_active', 'theme', 'require_approval')
    search_fields = ('name', 'slug', 'owner__email')
    readonly_fields = (
        'uuid', 'm_per_deg_lat', 'm_per_deg_lng', 'created_at', 'updated_at',
    )
    prepopulated_fields = {'slug': ('name',)}
    inlines = [DisplaySpaceInline]

    fieldsets = (
        (None, {
            'fields': ('uuid', 'owner', 'name', 'slug', 'description', 'location'),
        }),
        ('이미지', {
            'fields': ('representative_image', 'fallback_image'),
        }),
        ('설정', {
            'fields': ('theme', 'require_approval', 'is_active'),
        }),
        ('GPS / 그리드', {
            'fields': (
                'center_lat', 'center_lng',
                'bbox_min_lat', 'bbox_max_lat', 'bbox_min_lng', 'bbox_max_lng',
                'grid_origin_lat', 'grid_origin_lng',
                'grid_cell_size_m',
                'm_per_deg_lat', 'm_per_deg_lng',
            ),
            'description': 'center_lat 입력 시 m_per_deg_*가 자동 계산됩니다. '
                           'grid_origin이 비어있으면 bbox.min으로 자동 설정.',
        }),
        ('날짜', {
            'fields': ('created_at', 'updated_at'),
        }),
    )

    @admin.display(boolean=True, description='grid 설정')
    def has_grid(self, obj):
        return obj.has_grid


@admin.register(DisplaySpace)
class DisplaySpaceAdmin(admin.ModelAdmin):
    """전시 공간 어드민."""
    list_display = ('name', 'store', 'sort_order', 'is_active', 'created_at')
    list_filter = ('is_active',)
    search_fields = ('name', 'store__name')
    readonly_fields = ('uuid', 'created_at', 'updated_at')


@admin.register(StoreQRCode)
class StoreQRCodeAdmin(admin.ModelAdmin):
    """동적 QR 토큰/스캔 집계 어드민."""
    list_display = ('store', 'token', 'is_active', 'scan_count', 'last_scanned_at')
    list_filter = ('is_active',)
    search_fields = ('store__name', 'store__slug', 'token')
    readonly_fields = ('token', 'scan_count', 'last_scanned_at', 'created_at', 'updated_at')
    list_select_related = ('store',)


@admin.register(StoreQRCodeScan)
class StoreQRCodeScanAdmin(admin.ModelAdmin):
    """동적 QR 스캔 로그 어드민."""
    list_display = ('qr', 'user_agent', 'created_at')
    search_fields = ('qr__store__name', 'qr__store__slug', 'user_agent', 'ip_hash')
    readonly_fields = ('qr', 'ip_hash', 'user_agent', 'created_at', 'updated_at')
    list_select_related = ('qr', 'qr__store')
