"""
records.admin
─────────────
기록(Record) + RecordImage 어드민.
N+1 방지를 위해 list_select_related / inline 사용.
"""

from django.contrib import admin

from records.models import Record, RecordImage, RecordReport


class RecordImageInline(admin.TabularInline):
    """Record 어드민에서 이미지를 인라인으로 관리."""
    model = RecordImage
    extra = 0
    fields = ('image', 'sort_order', 'width', 'height')
    readonly_fields = ('object_key',)


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    """기록 어드민. 내용은 50자까지만 목록에 표시."""
    list_display = (
        'short_content', 'store', 'display_space', 'author',
        'status', 'sticker_type', 'cell_label', 'is_deleted', 'created_at',
    )
    list_filter = ('status', 'is_deleted', 'store', 'sticker_type')
    search_fields = ('content', 'author_nickname', 'author__email')
    readonly_fields = ('uuid', 'grid_x', 'grid_y', 'created_at', 'updated_at')
    list_select_related = ('store', 'display_space', 'author')
    inlines = [RecordImageInline]

    fieldsets = (
        (None, {
            'fields': ('uuid', 'store', 'display_space', 'author', 'author_nickname'),
        }),
        ('콘텐츠', {
            'fields': ('content', 'sticker_type', 'status'),
        }),
        ('GPS / 그리드', {
            'fields': ('latitude', 'longitude', 'grid_x', 'grid_y'),
            'description': 'lat/lng를 채우면 매장 grid 메타에 따라 grid_x/y가 자동 산출됩니다.',
        }),
        ('3D 위치 (비-GPS)', {
            'fields': ('position_x', 'position_y', 'position_z', 'style_data'),
            'classes': ('collapse',),
        }),
        ('소프트 삭제', {
            'fields': ('is_deleted', 'deleted_at'),
        }),
        ('날짜', {
            'fields': ('created_at', 'updated_at'),
        }),
    )

    @admin.display(description='내용')
    def short_content(self, obj):
        return obj.content[:50]

    @admin.display(description='셀')
    def cell_label(self, obj):
        if obj.grid_x is None:
            return '—'
        return f'{obj.grid_x}_{obj.grid_y}'


@admin.register(RecordImage)
class RecordImageAdmin(admin.ModelAdmin):
    list_display = ('id', 'record', 'sort_order', 'width', 'height', 'created_at')
    list_select_related = ('record',)
    readonly_fields = ('object_key', 'created_at', 'updated_at')
    search_fields = ('record__content', 'object_key')


@admin.register(RecordReport)
class RecordReportAdmin(admin.ModelAdmin):
    list_display = ('id', 'record', 'status', 'reason', 'created_at')
    list_filter = ('status',)
    list_select_related = ('record',)
    readonly_fields = ('created_at', 'updated_at')
    search_fields = ('record__content', 'reason')
