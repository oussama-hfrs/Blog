import re
from datetime import timedelta
from math import ceil

import bleach
import markdown
from django.db.models import Count, Q
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.text import slugify

ALLOWED_MARKDOWN_TAGS = [
    "a",
    "blockquote",
    "br",
    "code",
    "del",
    "em",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "hr",
    "img",
    "li",
    "ol",
    "p",
    "pre",
    "s",
    "strong",
    "table",
    "tbody",
    "td",
    "th",
    "thead",
    "tr",
    "ul",
]
ALLOWED_MARKDOWN_ATTRIBUTES = {
    "a": ["href", "rel", "title"],
    "img": ["src", "alt", "title"],
}


def unique_slug(model, value):
    base_slug = slugify(value) or "post"
    slug = base_slug
    suffix = 2
    while model.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    return slug


def published_posts():
    from .models import Post

    return (
        Post.objects.filter(
            status=Post.Status.PUBLISHED,
            published_at__lte=timezone.now(),
        )
        .annotate(like_count=Count("likes", distinct=True))
        .order_by("-published_at", "-created_at")
        .select_related("author")
        .prefetch_related("categories", "tags")
    )


def search_posts(query):
    return published_posts().filter(
        Q(title__icontains=query) | Q(body__icontains=query)
    )


def posts_by_author(author):
    return published_posts().filter(author=author)


def adjacent_published_posts(post):
    from .models import Post

    published = Post.objects.filter(
        status=Post.Status.PUBLISHED,
        published_at__lte=timezone.now(),
    )
    newer = published.filter(
        Q(published_at__gt=post.published_at)
        | Q(published_at=post.published_at, created_at__gt=post.created_at)
    ).order_by("published_at", "created_at")
    older = published.filter(
        Q(published_at__lt=post.published_at)
        | Q(published_at=post.published_at, created_at__lt=post.created_at)
    ).order_by("-published_at", "-created_at")
    return newer.first(), older.first()


def estimate_reading_time(source, words_per_minute=220):
    if words_per_minute <= 0:
        raise ValueError("words_per_minute must be greater than zero.")
    word_count = len(source.split())
    return max(1, ceil(word_count / words_per_minute))


def _nofollow_ugc(attrs, new=False):
    if (None, "href") in attrs:
        attrs[(None, "rel")] = "nofollow ugc"
    return attrs


def render_markdown(source):
    rendered = markdown.markdown(
        source,
        extensions=["fenced_code", "sane_lists", "tables"],
    )
    sanitized = bleach.clean(
        rendered,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes=ALLOWED_MARKDOWN_ATTRIBUTES,
        strip=True,
    )
    linked = bleach.linkify(
        sanitized,
        callbacks=[_nofollow_ugc],
        skip_tags=["code", "pre"],
    )
    return mark_safe(linked)


def markdown_link_count(source):
    return len(re.findall(r"<a\b", str(render_markdown(source)), flags=re.IGNORECASE))


def submission_rate_limit_message(user, now=None):
    from .models import Post

    now = now or timezone.now()
    recent_posts = Post.objects.filter(author=user)
    if user.date_joined >= now - timedelta(hours=24):
        if recent_posts.filter(created_at__gte=now - timedelta(days=1)).count() >= 2:
            return "New accounts can create up to 2 posts per 24 hours. Please try again later."
        return None

    if recent_posts.filter(created_at__gte=now - timedelta(hours=1)).count() >= 5:
        return "You can create up to 5 posts per hour. Please try again later."
    if recent_posts.filter(created_at__gte=now - timedelta(days=1)).count() >= 20:
        return "You can create up to 20 posts per day. Please try again later."
    return None
