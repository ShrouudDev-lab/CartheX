from django.contrib import admin

from .models import DocumentAccessLog, SellerProfile, VerificationEvent


class EventInline(admin.TabularInline):
    model = VerificationEvent
    extra = 0
    can_delete = False
    readonly_fields = ('kind', 'actor', 'reason', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ('display_name', 'user', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('display_name', 'user__username', 'user__phone')
    readonly_fields = ('user', 'status', 'docs_expire_at')  # decisions go through the review page
    inlines = [EventInline]

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser  # deleting a profile erases its history


@admin.register(DocumentAccessLog)
class DocumentAccessLogAdmin(admin.ModelAdmin):
    """Audit trail: readable, never editable or deletable from the admin."""
    list_display = ('created_at', 'user', 'owner_username', 'document_kind', 'ip')
    list_filter = ('document_kind',)
    search_fields = ('owner_username', 'user__username', 'ip')
    readonly_fields = ('created_at', 'user', 'owner_username', 'document_kind', 'profile', 'document', 'ip')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
