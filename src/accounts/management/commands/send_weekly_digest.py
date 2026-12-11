from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string
from django.utils import timezone
from django.utils.translation import get_language

from accounts.models import Profile
from accounts.services import weekly_digest_unsubscribe_url
from posts.models import Post


class Command(BaseCommand):
    help = "Email opted-in members recent posts from authors they follow."

    def add_arguments(self, parser):
        parser.add_argument(
            "--dry-run",
            action="store_true",
            help="List eligible recipients without sending email.",
        )

    def handle(self, *args, **options):
        now = timezone.now()
        since = now - timedelta(days=7)
        profiles = Profile.objects.filter(weekly_digest=True).select_related("user")
        eligible_count = 0
        sent_count = 0

        for profile in profiles.iterator():
            user = profile.user
            if not user.email:
                self.stderr.write(
                    f"Skipping {user.get_username()}: no email address is set."
                )
                continue

            posts = list(
                Post.objects.filter(
                    author__followers__follower=user,
                    status=Post.Status.PUBLISHED,
                    published_at__gte=since,
                    published_at__lte=now,
                )
                .select_related("author")
                .order_by("published_at", "pk")
                .distinct()
            )
            if not posts:
                continue

            eligible_count += 1
            if options["dry_run"]:
                self.stdout.write(f"Would send {len(posts)} post(s) to {user.email}.")
                continue

            context = {
                "posts": posts,
                "site_url": settings.SITE_URL,
                "unsubscribe_url": weekly_digest_unsubscribe_url(user),
                "language_code": get_language() or settings.LANGUAGE_CODE,
            }
            subject = render_to_string(
                "accounts/email/weekly_digest_subject.txt",
                context,
            ).strip()
            text_body = render_to_string(
                "accounts/email/weekly_digest.txt",
                context,
            )
            html_body = render_to_string(
                "accounts/email/weekly_digest.html",
                context,
            )
            message = EmailMultiAlternatives(
                subject,
                text_body,
                to=[user.email],
            )
            message.attach_alternative(html_body, "text/html")
            if not message.send(fail_silently=False):
                raise CommandError(f"Weekly digest email was not sent to {user.email}.")
            sent_count += 1

        if options["dry_run"]:
            self.stdout.write(
                f"Dry run complete: {eligible_count} eligible recipient(s); no email sent."
            )
        else:
            self.stdout.write(f"Weekly digest complete: {sent_count} email(s) sent.")
