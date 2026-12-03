from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from accounts.models import Follow, Notification
from accounts.services import create_notification

from .models import Post


@receiver(pre_save, sender=Post)
def remember_post_status(sender, instance, **kwargs):
    if instance._state.adding:
        instance._previous_status = None
    else:
        instance._previous_status = (
            sender.objects.filter(pk=instance.pk)
            .values_list(
                "status",
                flat=True,
            )
            .first()
        )


@receiver(post_save, sender=Post)
def notify_followers_of_new_posts(sender, instance, created, **kwargs):
    if instance.status != Post.Status.PUBLISHED:
        return
    if not created and instance._previous_status == Post.Status.PUBLISHED:
        return

    followers = Follow.objects.filter(author=instance.author).select_related("follower")
    for follow in followers.iterator():
        create_notification(
            recipient=follow.follower,
            actor=instance.author,
            verb=Notification.Verb.NEW_POST,
            target=instance,
        )
