from django.contrib import admin

from .models import DocumentAccessLog, SellerProfile, VerificationEvent


class EventInline(admin.TabularInline):
    model = VerificationEvent
    extra = 0
    can_delete = False
    readonly_fields = ('kind', 'actor', 'reason', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(SellerProfile)
class SellerProfileAdmin(admin.ModelAdmin):
    list_display = ('display_name', 'user', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('display_name', 'user__username', 'user__phone')
    readonly_fields = ('user', 'status', 'docs_expire_at')  # decisions go through the review page
    inlines = [EventInline]


@admin.register(DocumentAccessLog)
class DocumentAccessLogAdmin(admin.ModelAdmin):
    list_display = ('created_at', 'user', 'document')
    readonly_fields = ('created_at', 'user', 'document')

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
