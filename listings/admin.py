from django.contrib import admin

from .models import Category, Comment, Like, Listing, ListingPhoto


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ('name', 'slug', 'position')
    prepopulated_fields = {'slug': ('name',)}


class PhotoInline(admin.TabularInline):
    model = ListingPhoto
    extra = 0
    fields = ('image', 'position')
    readonly_fields = ('image',)


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ('title', 'seller', 'category', 'price', 'city', 'status', 'created_at')
    list_filter = ('status', 'category', 'city', 'condition')
    search_fields = ('title', 'description', 'seller__username')
    raw_id_fields = ('seller',)
    inlines = [PhotoInline]


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ('listing', 'author', 'created_at', 'hidden')
    list_filter = ('hidden',)
    search_fields = ('body', 'author__username')
    raw_id_fields = ('listing', 'author', 'hidden_by')


admin.site.register(Like)
