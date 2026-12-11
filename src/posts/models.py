import os
from uuid import uuid4

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .services import estimate_reading_time, unique_slug


def post_cover_upload_to(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    return f"covers/{uuid4().hex}{extension}"


class Category(models.Model):
    name = models.CharField(max_length=100, unique=True)
    slug = models.SlugField(max_length=120, unique=True, blank=True)
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "categories"

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("posts:category", kwargs={"slug": self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Category, self.name)
        super().save(*args, **kwargs)


class TopicLog(models.Model):
    topic = models.CharField(max_length=200)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        blank=True,
        null=True,
    )
    run_date = models.DateField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["topic", "run_date"],
                name="unique_topic_log_topic_date",
            ),
        ]

    def __str__(self):
        return f"{self.topic} ({self.run_date})"


class Tag(models.Model):
    name = models.CharField(max_length=80, unique=True)
    slug = models.SlugField(max_length=100, unique=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        return reverse("posts:tag", kwargs={"slug": self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Tag, self.name)
        super().save(*args, **kwargs)


class Series(models.Model):
    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    description = models.TextField(blank=True)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="post_series",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]
        verbose_name_plural = "series"

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("posts:series-detail", kwargs={"slug": self.slug})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Series, self.title)
        super().save(*args, **kwargs)


class Post(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PUBLISHED = "published", _("Published")
        REMOVED = "removed", _("Removed")

    title = models.CharField(max_length=200)
    slug = models.SlugField(max_length=220, unique=True, blank=True)
    body = models.TextField(help_text=_("Write the post body in Markdown."))
    cover_image = models.ImageField(
        upload_to=post_cover_upload_to,
        blank=True,
    )
    cover_thumbnail = models.ImageField(
        upload_to=post_cover_upload_to,
        blank=True,
    )
    cover_alt = models.CharField(
        max_length=300,
        blank=True,
        help_text=_("Describe the cover image; leave blank to use the article title."),
    )
    image_credit = models.CharField(max_length=300, blank=True)
    image_source_url = models.URLField(blank=True)
    image_license = models.CharField(max_length=300, blank=True)
    image_source_id = models.CharField(
        max_length=300,
        blank=True,
        null=True,
        unique=True,
    )
    image_kind = models.CharField(
        max_length=20,
        choices=[
            ("stock", "Stock"),
            ("generated", "Generated"),
        ],
        blank=True,
    )
    is_auto_generated = models.BooleanField(default=False)
    excerpt = models.CharField(max_length=300, blank=True)
    language = models.CharField(
        _("Article language"),
        max_length=2,
        choices=settings.LANGUAGES,
        default="en",
    )
    status = models.CharField(
        max_length=10,
        choices=Status.choices,
        default=Status.DRAFT,
    )
    view_count = models.PositiveIntegerField(default=0)
    removed_reason = models.TextField(blank=True)
    published_at = models.DateTimeField(blank=True, null=True)
    series = models.ForeignKey(
        Series,
        on_delete=models.SET_NULL,
        related_name="posts",
        blank=True,
        null=True,
    )
    series_order = models.PositiveIntegerField(default=1)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="posts",
    )
    categories = models.ManyToManyField(
        Category,
        related_name="posts",
        blank=True,
    )
    tags = models.ManyToManyField(
        Tag,
        related_name="posts",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-published_at", "-created_at"]
        indexes = [
            models.Index(fields=["status", "published_at"]),
            models.Index(fields=["created_at"]),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("posts:detail", kwargs={"slug": self.slug})

    @property
    def reading_time(self):
        return estimate_reading_time(self.body)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(Post, self.title)
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)


class PostViewDaily(models.Model):
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="daily_views",
    )
    date = models.DateField()
    count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["date"]
        constraints = [
            models.UniqueConstraint(
                fields=["post", "date"],
                name="unique_post_daily_view_date",
            ),
        ]
        indexes = [
            models.Index(fields=["date", "post"]),
        ]

    def __str__(self):
        return f"{self.post} views on {self.date}: {self.count}"


class Like(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="post_likes",
    )
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="likes",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "post"],
                name="unique_like_per_user_post",
            ),
        ]

    def __str__(self):
        return f"{self.user} likes {self.post}"


class Bookmark(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="post_bookmarks",
    )
    post = models.ForeignKey(
        Post,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "post"],
                name="unique_bookmark_per_user_post",
            ),
        ]

    def __str__(self):
        return f"{self.user} bookmarked {self.post}"
