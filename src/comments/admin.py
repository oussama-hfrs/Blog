from django.contrib import admin, messages

from .models import Comment


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("post", "author", "approved", "created_at")
    list_filter = ("approved", "created_at")
    search_fields = ("body", "author__username", "post__title")
    list_select_related = ("post", "author")
    actions = ("approve_selected",)

    @admin.action(description="Approve selected comments")
    def approve_selected(self, request, queryset):
        updated = queryset.update(approved=True)
        self.message_user(
            request,
            f"Approved {updated} comment(s).",
            messages.SUCCESS,
        )
