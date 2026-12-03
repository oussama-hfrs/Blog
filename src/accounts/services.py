from django.core.mail import send_mail

from .models import Notification, Profile


def create_notification(*, recipient, actor, verb, target):
    if actor is not None and recipient.pk == actor.pk:
        return None

    notification = Notification.objects.create(
        recipient=recipient,
        actor=actor,
        verb=verb,
        target=target,
    )
    if (
        recipient.email
        and Profile.objects.filter(
            user=recipient,
            email_notifications=True,
        ).exists()
    ):
        target_name = (
            getattr(target, "title", None)
            or getattr(target, "username", None)
            or getattr(getattr(target, "post", None), "title", None)
            or "your account"
        )
        actor_name = actor.get_username() if actor else "Fieldnotes"
        send_mail(
            subject=f"Fieldnotes: {notification.get_verb_display()}",
            message=f"{actor_name}: {notification.get_verb_display()}. {target_name}",
            from_email=None,
            recipient_list=[recipient.email],
            fail_silently=False,
        )
    return notification


def notify_approved_comment(comment):
    if comment.parent_id:
        parent_author = comment.parent.author
        create_notification(
            recipient=parent_author,
            actor=comment.author,
            verb=Notification.Verb.REPLY_TO_COMMENT,
            target=comment,
        )
        if parent_author.pk != comment.post.author_id:
            create_notification(
                recipient=comment.post.author,
                actor=comment.author,
                verb=Notification.Verb.COMMENT_ON_POST,
                target=comment,
            )
    else:
        create_notification(
            recipient=comment.post.author,
            actor=comment.author,
            verb=Notification.Verb.COMMENT_ON_POST,
            target=comment,
        )
