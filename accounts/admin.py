from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import PhoneVerification, User


@admin.register(User)
class CarthexUserAdmin(UserAdmin):
    list_display = ('username', 'phone', 'phone_verified', 'role', 'city', 'is_active')
    list_filter = ('role', 'phone_verified', 'is_active', 'city')
    search_fields = ('username', 'phone', 'email')
    fieldsets = UserAdmin.fieldsets + (
        ('CartheX', {'fields': ('role', 'phone', 'phone_verified', 'city')}),
    )
    add_fieldsets = UserAdmin.add_fieldsets + (
        ('CartheX', {'fields': ('role', 'phone', 'city')}),
    )


@admin.register(PhoneVerification)
class PhoneVerificationAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'created_at', 'attempts', 'used')
    readonly_fields = [f.name for f in PhoneVerification._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
