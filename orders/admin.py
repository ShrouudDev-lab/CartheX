from django.contrib import admin

from .models import Order, OrderEvent, Review


class EventInline(admin.TabularInline):
    model = OrderEvent
    extra = 0
    can_delete = False
    readonly_fields = ('status', 'actor', 'note', 'created_at')

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ('id', 'title', 'buyer', 'seller', 'price', 'city', 'status', 'created_at')
    list_filter = ('status', 'city')
    search_fields = ('title', 'buyer__username', 'seller__username', 'phone')
    readonly_fields = ('listing', 'buyer', 'seller', 'title', 'price', 'status')  # transitions go through the site
    inlines = [EventInline]


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('seller', 'author', 'rating', 'hidden', 'created_at')
    list_filter = ('rating', 'hidden')
