import os
from uuid import uuid4

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


def profile_avatar_upload_to(instance, filename):
    extension = os.path.splitext(filename)[1].lower()
    return f"avatars/{uuid4().hex}{extension}"


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )
    banned_from_publishing = models.BooleanField(default=False)
    email_verified = models.BooleanField(default=False)
    avatar = models.ImageField(upload_to=profile_avatar_upload_to, blank=True)
    bio = models.CharField(max_length=300, blank=True)
    website = models.URLField(max_length=200, blank=True)
    social_links = models.JSONField(default=list, blank=True)
    email_notifications = models.BooleanField(default=False)
    weekly_digest = models.BooleanField(
        default=False,
        help_text=_("Receive a weekly email with new posts from authors you follow."),
    )

    def __str__(self):
        return f"Profile for {self.user}"


class Follow(models.Model):
    follower = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="following",
    )
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="followers",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["follower", "author"],
                name="unique_follow_per_user",
            ),
            models.CheckConstraint(
                condition=~Q(follower=F("author")),
                name="follow_cannot_be_self",
            ),
        ]

    def __str__(self):
        return f"{self.follower} follows {self.author}"


class Notification(models.Model):
    class Verb(models.TextChoices):
        COMMENT_ON_POST = "comment", _("Comment on your post")
        REPLY_TO_COMMENT = "reply", _("Reply to your comment")
        LIKE_ON_POST = "like", _("Like on your post")
        NEW_FOLLOWER = "follow", _("New follower")
        NEW_POST = "new_post", _("New post by someone you follow")
        POST_REMOVED = "post_removed", _("Your post was removed")
        POST_RESTORED = "post_restored", _("Your post was restored")

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
        related_name="acted_notifications",
    )
    verb = models.CharField(max_length=20, choices=Verb.choices)
    content_type = models.ForeignKey(
        ContentType,
        blank=True,
        null=True,
        on_delete=models.SET_NULL,
    )
    object_id = models.PositiveBigIntegerField(blank=True, null=True)
    target = GenericForeignKey("content_type", "object_id")
    read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "read", "created_at"]),
        ]

    @property
    def target_url(self):
        from comments.models import Comment
        from posts.models import Post

        if isinstance(self.target, Post):
            return self.target.get_absolute_url()
        if isinstance(self.target, Comment):
            return f"{self.target.post.get_absolute_url()}#comments"
        if self.target and hasattr(self.target, "get_username"):
            return reverse("public_profile", args=[self.target.get_username()])
        return ""
