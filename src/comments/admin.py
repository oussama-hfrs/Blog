from django.contrib import admin, messages
from django.utils import timezone
from django.utils.translation import gettext as _

from accounts.services import notify_approved_comment

from .models import Comment, Report


@admin.register(Comment)
class CommentAdmin(admin.ModelAdmin):
    list_display = ("post", "author", "approved", "hidden", "created_at")
    list_filter = ("approved", "hidden", "created_at")
    search_fields = ("body", "author__username", "post__title")
    list_select_related = ("post", "author")
    actions = ("approve_selected",)

    @admin.action(description="Approve selected comments")
    def approve_selected(self, request, queryset):
        newly_approved = list(
            queryset.filter(approved=False).select_related(
                "author",
                "post__author",
                "parent__author",
            )
        )
        updated = queryset.update(approved=True)
        for comment in newly_approved:
            notify_approved_comment(comment)
        self.message_user(
            request,
            _("Approved %(count)s comment(s).") % {"count": updated},
            messages.SUCCESS,
        )


@admin.register(Report)
class ReportAdmin(admin.ModelAdmin):
    list_display = (
        "content_type",
        "object_id",
        "reporter",
        "reason",
        "status",
        "created_at",
    )
    list_filter = ("status", "reason", "content_type", "created_at")
    search_fields = ("note", "reporter__username")
    list_select_related = ("content_type", "reporter", "reviewed_by")
    actions = ("mark_reviewed", "dismiss_selected")

    @admin.action(description="Mark selected reports reviewed")
    def mark_reviewed(self, request, queryset):
        updated = queryset.update(
            status=Report.Status.REVIEWED,
            reviewed_at=timezone.now(),
            reviewed_by=request.user,
        )
        self.message_user(
            request,
            _("Reviewed %(count)s report(s).") % {"count": updated},
            messages.SUCCESS,
        )

    @admin.action(description="Dismiss selected reports")
    def dismiss_selected(self, request, queryset):
        updated = queryset.update(
            status=Report.Status.DISMISSED,
            reviewed_at=timezone.now(),
            reviewed_by=request.user,
        )
        self.message_user(
            request,
            _("Dismissed %(count)s report(s).") % {"count": updated},
            messages.SUCCESS,
        )
