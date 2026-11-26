from django.contrib import admin

from .models import ModerationAction


@admin.register(ModerationAction)
class ModerationActionAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'actor', 'kind', 'target', 'reason')
    list_filter = ('kind',)
    readonly_fields = ('created_at', 'actor', 'kind', 'target', 'target_user', 'reason')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
