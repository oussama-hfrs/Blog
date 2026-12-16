import re
from datetime import timedelta
from math import ceil

import bleach
import markdown
from django.db import transaction
from django.db.models import Count, F, Q, Sum
from django.utils import timezone
from django.utils.safestring import mark_safe
from django.utils.text import slugify
from django.utils.translation import gettext as _
from pygments.token import STANDARD_TYPES

ALLOWED_MARKDOWN_TAGS = [
    "a",
    "blockquote",
    "br",
    "code",
    "del",
    "div",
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
    "span",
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
PYGMENTS_TOKEN_CLASSES = (frozenset(STANDARD_TYPES.values()) - {""}) | {"hll"}
MARKDOWN_WRAPPER_CLASSES = {"codehilite", "toc"}


def _allowed_markdown_attribute(tag, name, value):
    if name == "class":
        classes = set(value.split())
        if tag == "div":
            return bool(classes) and classes <= MARKDOWN_WRAPPER_CLASSES
        if tag == "span":
            return bool(classes) and classes <= PYGMENTS_TOKEN_CLASSES
        return False
    if name == "dir":
        return value == "ltr" and tag in {"div", "pre", "code"}
    if name == "id":
        return tag in {f"h{level}" for level in range(1, 7)}
    return name in ALLOWED_MARKDOWN_ATTRIBUTES.get(tag, ())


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
        .annotate(
            like_count=Count("likes", distinct=True),
            comment_count=Count(
                "comments",
                filter=Q(
                    comments__approved=True,
                    comments__hidden=False,
                    comments__is_deleted=False,
                ),
                distinct=True,
            ),
        )
        .order_by("-published_at", "-created_at")
        .select_related("author")
        .prefetch_related("categories", "tags")
    )


def categories_with_published_article_counts():
    from .models import Category, Post

    return Category.objects.annotate(
        published_article_count=Count(
            "posts",
            filter=Q(
                posts__status=Post.Status.PUBLISHED,
                posts__published_at__lte=timezone.now(),
            ),
            distinct=True,
        )
    ).order_by("name")


def search_posts(query):
    return published_posts().filter(
        Q(title__icontains=query) | Q(body__icontains=query)
    )


def posts_by_author(author):
    return published_posts().filter(author=author)


def published_series():
    from .models import Post, Series

    return Series.objects.filter(
        posts__status=Post.Status.PUBLISHED,
        posts__published_at__lte=timezone.now(),
    ).distinct()


@transaction.atomic
def record_post_view(post, viewed_at=None):
    from .models import Post, PostViewDaily

    viewed_at = viewed_at or timezone.now()
    view_date = timezone.localdate(viewed_at)
    daily_views, created = PostViewDaily.objects.get_or_create(
        post_id=post.pk,
        date=view_date,
        defaults={"count": 1},
    )
    if not created:
        PostViewDaily.objects.filter(pk=daily_views.pk).update(count=F("count") + 1)

    Post.objects.filter(pk=post.pk).update(view_count=F("view_count") + 1)
    post.view_count += 1


def author_posts_with_stats(author, sort="-updated_at"):
    from .models import Post

    sort_fields = {
        "updated_at": "updated_at",
        "views": "view_count",
        "likes": "like_count",
        "bookmarks": "bookmark_count",
        "comments": "approved_comment_count",
    }
    descending = sort.startswith("-")
    sort_key = sort[1:] if descending else sort
    if sort_key not in sort_fields:
        sort = "-updated_at"
        descending = True
        sort_key = "updated_at"

    posts = (
        Post.objects.filter(author=author)
        .annotate(
            like_count=Count("likes", distinct=True),
            bookmark_count=Count("bookmarks", distinct=True),
            approved_comment_count=Count(
                "comments",
                filter=Q(
                    comments__approved=True,
                    comments__hidden=False,
                    comments__is_deleted=False,
                ),
                distinct=True,
            ),
        )
        .order_by(
            f"{'-' if descending else ''}{sort_fields[sort_key]}",
            "-updated_at",
        )
    )
    return posts, sort


def author_dashboard_totals(author, today=None):
    from comments.models import Comment

    from .models import Bookmark, Like, Post, PostViewDaily

    author_posts = Post.objects.filter(author=author)
    totals = {
        "views": author_posts.aggregate(total=Sum("view_count"))["total"] or 0,
        "likes": Like.objects.filter(post__author=author).count(),
        "bookmarks": Bookmark.objects.filter(post__author=author).count(),
        "comments": Comment.objects.filter(
            post__author=author,
            approved=True,
            hidden=False,
            is_deleted=False,
        ).count(),
    }

    today = today or timezone.localdate()
    first_day = today - timedelta(days=29)
    counts_by_date = dict(
        PostViewDaily.objects.filter(
            post__author=author,
            date__gte=first_day,
            date__lte=today,
        )
        .values("date")
        .annotate(total=Sum("count"))
        .values_list("date", "total")
    )
    max_count = max(counts_by_date.values(), default=0)
    daily_views = []
    for offset in range(30):
        view_date = first_day + timedelta(days=offset)
        count = counts_by_date.get(view_date, 0)
        daily_views.append(
            {
                "date": view_date,
                "count": count,
                "height": round(count / max_count * 100) if max_count else 0,
            }
        )
    return totals, daily_views


def popular_posts(limit=5, now=None, language=None):

    now = now or timezone.now()
    posts = published_posts().filter(published_at__gte=now - timedelta(days=30))
    if language:
        posts = posts.filter(language=language)
    return posts.annotate(popularity_score=F("view_count") + F("like_count")).order_by(
        "-popularity_score", "-published_at", "-created_at"
    )[:limit]


def related_published_posts(post, limit=3):

    category_ids = [category.pk for category in post.categories.all()]
    tag_ids = [tag.pk for tag in post.tags.all()]
    if not category_ids and not tag_ids:
        return published_posts().none()

    matches = Q()
    if category_ids:
        matches |= Q(categories__pk__in=category_ids)
    if tag_ids:
        matches |= Q(tags__pk__in=tag_ids)
    return (
        published_posts()
        .filter(matches)
        .exclude(pk=post.pk)
        .annotate(
            category_matches=Count(
                "categories",
                filter=Q(categories__pk__in=category_ids),
                distinct=True,
            ),
            tag_matches=Count(
                "tags",
                filter=Q(tags__pk__in=tag_ids),
                distinct=True,
            ),
        )
        .annotate(relevance=F("category_matches") + F("tag_matches"))
        .order_by("-relevance", "-published_at", "-created_at")[:limit]
    )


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
        extensions=["fenced_code", "codehilite", "sane_lists", "tables"],
        extension_configs={"codehilite": {"guess_lang": False}},
    )
    rendered = re.sub(
        r'<div class="codehilite">',
        '<div class="codehilite" dir="ltr">',
        rendered,
    )
    rendered = re.sub(r"<pre(?=[\s>])", '<pre dir="ltr"', rendered)
    sanitized = bleach.clean(
        rendered,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes=_allowed_markdown_attribute,
        strip=True,
    )
    linked = bleach.linkify(
        sanitized,
        callbacks=[_nofollow_ugc],
        skip_tags=["code", "pre"],
    )
    return mark_safe(linked)


def render_markdown_with_toc(source):
    markdown_parser = markdown.Markdown(
        extensions=["fenced_code", "codehilite", "sane_lists", "tables", "toc"],
        extension_configs={"codehilite": {"guess_lang": False}},
    )
    rendered = markdown_parser.convert(source)
    rendered = re.sub(
        r'<div class="codehilite">',
        '<div class="codehilite" dir="ltr">',
        rendered,
    )
    rendered = re.sub(r"<pre(?=[\s>])", '<pre dir="ltr"', rendered)
    heading_count = sum(
        1 + sum(1 for _ in _walk_toc_tokens(item["children"]))
        for item in markdown_parser.toc_tokens
    )
    sanitized_body = bleach.clean(
        rendered,
        tags=ALLOWED_MARKDOWN_TAGS,
        attributes=_allowed_markdown_attribute,
        strip=True,
    )
    linked_body = bleach.linkify(
        sanitized_body,
        callbacks=[_nofollow_ugc],
        skip_tags=["code", "pre"],
    )
    if heading_count < 3:
        return mark_safe(linked_body), ""

    sanitized_toc = bleach.clean(
        markdown_parser.toc,
        tags=["div", "ul", "li", "a"],
        attributes=_allowed_markdown_attribute,
        strip=True,
    )
    return mark_safe(linked_body), mark_safe(sanitized_toc)


def _walk_toc_tokens(tokens):
    for token in tokens:
        yield token
        yield from _walk_toc_tokens(token["children"])


def markdown_link_count(source):
    return len(re.findall(r"<a\b", str(render_markdown(source)), flags=re.IGNORECASE))


def submission_rate_limit_message(user, now=None):
    from .models import Post

    now = now or timezone.now()
    recent_posts = Post.objects.filter(author=user)
    if user.date_joined >= now - timedelta(hours=24):
        if recent_posts.filter(created_at__gte=now - timedelta(days=1)).count() >= 2:
            return _(
                "New accounts can create up to 2 posts per 24 hours. Please try again later."
            )
        return None

    if recent_posts.filter(created_at__gte=now - timedelta(hours=1)).count() >= 5:
        return _("You can create up to 5 posts per hour. Please try again later.")
    if recent_posts.filter(created_at__gte=now - timedelta(days=1)).count() >= 20:
        return _("You can create up to 20 posts per day. Please try again later.")
    return None
