from math import ceil

import bleach
import markdown
from django.db.models import Q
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
    "a": ["href", "title"],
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
    return mark_safe(sanitized)
