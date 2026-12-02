from datetime import timedelta

from django.utils import timezone

from .models import Comment

RATE_LIMIT_COUNT = 5
RATE_LIMIT_WINDOW = timedelta(minutes=10)


def is_rate_limited(user, now=None):
    now = now or timezone.now()
    recent_count = Comment.objects.filter(
        author=user,
        created_at__gte=now - RATE_LIMIT_WINDOW,
    ).count()
    return recent_count >= RATE_LIMIT_COUNT


def create_comment(*, post, author, body):
    return Comment.objects.create(
        post=post,
        author=author,
        body=body,
        approved=False,
    )
