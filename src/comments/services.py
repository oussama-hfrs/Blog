from datetime import timedelta

from django.conf import settings
from django.contrib.contenttypes.models import ContentType
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from django.utils.translation import gettext as _

from posts.models import Post

from .models import Comment, Report

RATE_LIMIT_COUNT = 5
RATE_LIMIT_WINDOW = timedelta(minutes=10)
AUTO_HIDE_REASON = _("Automatically hidden after reaching the report threshold.")


class DuplicateReportError(Exception):
    pass


def is_rate_limited(user, now=None):
    now = now or timezone.now()
    recent_count = Comment.objects.filter(
        author=user,
        created_at__gte=now - RATE_LIMIT_WINDOW,
    ).count()
    return recent_count >= RATE_LIMIT_COUNT


def has_recent_reported_removal(author, now=None):
    now = now or timezone.now()
    cutoff = now - timedelta(days=30)
    post_content_type = ContentType.objects.get_for_model(Post)
    comment_content_type = ContentType.objects.get_for_model(Comment)
    removed_post_ids = Post.objects.filter(
        author=author,
        status=Post.Status.REMOVED,
        removed_reason__gt="",
    ).values("pk")
    removed_comment_ids = Comment.objects.filter(
        author=author,
        hidden=True,
        removed_reason__gt="",
    ).values("pk")

    return (
        Report.objects.filter(
            Q(created_at__gte=cutoff) | Q(reviewed_at__gte=cutoff),
        )
        .filter(
            Q(
                content_type=post_content_type,
                object_id__in=removed_post_ids,
            )
            | Q(
                content_type=comment_content_type,
                object_id__in=removed_comment_ids,
            )
        )
        .exists()
    )


def should_auto_approve_comment(author, now=None):
    from accounts.models import Profile

    threshold = getattr(settings, "COMMENT_TRUSTED_THRESHOLD", 3)
    if Profile.objects.filter(user=author, banned_from_publishing=True).exists():
        return False

    trusted_comment_count = Comment.objects.filter(
        author=author,
        approved=True,
        hidden=False,
        is_deleted=False,
        removed_reason="",
    ).count()
    if trusted_comment_count < threshold:
        return False

    return not has_recent_reported_removal(author, now=now)


def create_comment(*, post, author, body, parent=None):
    if parent and parent.parent_id:
        parent = parent.parent
    comment = Comment.objects.create(
        post=post,
        author=author,
        body=body,
        approved=should_auto_approve_comment(author),
        parent=parent,
    )
    if comment.approved:
        from accounts.services import notify_approved_comment

        notify_approved_comment(comment)
    return comment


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
