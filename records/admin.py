"""
records.admin
─────────────
기록(Record) 어드민 설정.
N+1 방지를 위해 list_select_related 사용.
"""

from django.contrib import admin

from records.models import Record


@admin.register(Record)
class RecordAdmin(admin.ModelAdmin):
    """기록 어드민. 내용은 50자까지만 목록에 표시."""
    list_display = (
        'short_content', 'store', 'display_space', 'author',
        'status', 'is_deleted', 'created_at',
    )
    list_filter = ('status', 'is_deleted', 'store')
    search_fields = ('content', 'author_nickname', 'author__email')
    readonly_fields = ('uuid', 'created_at', 'updated_at')
    list_select_related = ('store', 'display_space', 'author')  # FK 조인으로 N+1 방지

    @admin.display(description='내용')
    def short_content(self, obj):
        """목록에서 내용을 50자로 잘라서 표시."""
        return obj.content[:50]
