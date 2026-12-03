from django.contrib import admin

from .models import Follow, Notification, Profile


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "banned_from_publishing", "email_verified")
    list_filter = ("banned_from_publishing", "email_verified")
    search_fields = ("user__username", "user__email")
    autocomplete_fields = ("user",)


@admin.register(Follow)
class FollowAdmin(admin.ModelAdmin):
    list_display = ("follower", "author", "created_at")
    search_fields = ("follower__username", "author__username")
    list_select_related = ("follower", "author")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("recipient", "actor", "verb", "read", "created_at")
    list_filter = ("verb", "read", "created_at")
    search_fields = ("recipient__username", "actor__username")
    list_select_related = ("recipient", "actor", "content_type")
