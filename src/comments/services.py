from datetime import timedelta

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.utils import timezone

from posts.models import Post

from .models import Comment, Report

RATE_LIMIT_COUNT = 5
RATE_LIMIT_WINDOW = timedelta(minutes=10)
AUTO_HIDE_REASON = "Automatically hidden after reaching the report threshold."


class DuplicateReportError(Exception):
    pass


def is_rate_limited(user, now=None):
    now = now or timezone.now()
    recent_count = Comment.objects.filter(
        author=user,
        created_at__gte=now - RATE_LIMIT_WINDOW,
    ).count()
    return recent_count >= RATE_LIMIT_COUNT


def create_comment(*, post, author, body, parent=None):
    if parent and parent.parent_id:
        parent = parent.parent
    return Comment.objects.create(
        post=post,
        author=author,
        body=body,
        approved=False,
        parent=parent,
    )


@transaction.atomic
def create_report(*, target, reporter, reason, note=""):
    content_type = ContentType.objects.get_for_model(target)
    report, created = Report.objects.get_or_create(
        reporter=reporter,
        content_type=content_type,
        object_id=target.pk,
        defaults={"reason": reason, "note": note},
    )
    if not created:
        raise DuplicateReportError

    report_count = (
        Report.objects.filter(content_type=content_type, object_id=target.pk)
        .values("reporter_id")
        .distinct()
        .count()
    )
    threshold = getattr(settings, "REPORT_AUTO_HIDE_THRESHOLD", 3)
    auto_hidden = report_count >= threshold
    if auto_hidden:
        if isinstance(target, Post) and target.status != Post.Status.REMOVED:
            target.status = Post.Status.REMOVED
            target.removed_reason = AUTO_HIDE_REASON
            target.save(update_fields=["status", "removed_reason"])
            from accounts.models import Notification
            from accounts.services import create_notification

            create_notification(
                recipient=target.author,
                actor=reporter,
                verb=Notification.Verb.POST_REMOVED,
                target=target,
            )
        elif isinstance(target, Comment) and not target.hidden:
            target.hidden = True
            target.removed_reason = AUTO_HIDE_REASON
            target.save(update_fields=["hidden", "removed_reason"])
    return report, auto_hidden
