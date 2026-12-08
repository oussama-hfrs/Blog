from datetime import date

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone
from django.utils.text import slugify

from posts.image_services import (
    ImageProviderError,
    attach_candidate,
    choose_image,
)
from posts.models import Category, Post, TopicLog


class Command(BaseCommand):
    help = "Create one auto-generated daily article with a cover image."

    def add_arguments(self, parser):
        parser.add_argument("--dry-run", action="store_true")
        parser.add_argument("--topic", default="")
        parser.add_argument("--category", default="")

    def handle(self, *args, **options):
        run_date = timezone.localdate()
        topic = (options["topic"] or "").strip()
        category_name = (options["category"] or "").strip()

        if not category_name:
            category_name = "Technology"
        if options["dry_run"]:
            category = Category.objects.filter(name__iexact=category_name).first()
            if category is None:
                category = Category(name=category_name, slug=slugify(category_name))
        else:
            category, _ = Category.objects.get_or_create(
                name=category_name,
                defaults={"slug": slugify(category_name)},
            )

        if not topic:
            topic = self._topic_for_date(category_name, run_date)

        if options["dry_run"]:
            candidate = choose_image(topic, category.name, dry_run=True)
            self.stdout.write(
                f"DRY RUN provider={candidate.kind} id={candidate.provider_id} "
                f"credit={candidate.credit or '(none)'}"
            )
            return

        if TopicLog.objects.filter(topic=topic, run_date=run_date).exists():
            self.stdout.write(
                self.style.WARNING("Today's article and topic already exist.")
            )
            return
        if Post.objects.filter(
            is_auto_generated=True,
            published_at__date=run_date,
        ).exists():
            self.stdout.write(
                self.style.WARNING("Today's auto-generated article already exists.")
            )
            return

        author = get_user_model().objects.filter(is_staff=True).first()
        if author is None:
            author = get_user_model().objects.filter(is_superuser=True).first()
        if author is None:
            raise CommandError(
                "Create a staff or superuser account before generating articles."
            )

        post = Post(
            title=topic,
            body=self._article_body(topic, category.name),
            excerpt=f"A daily Fieldnotes guide to {topic}.",
            status=Post.Status.PUBLISHED,
            author=author,
            is_auto_generated=True,
        )
        try:
            candidate = choose_image(topic, category.name)
        except ImageProviderError as exc:
            self.stdout.write(self.style.WARNING(f"No cover selected: {exc}"))
            candidate = None

        written_names = []
        try:
            with transaction.atomic():
                post.save()
                post.categories.add(category)
                if candidate is not None:
                    written_names = attach_candidate(
                        post, candidate, topic, category.name
                    )
                    post.save(
                        update_fields=[
                            "cover_image",
                            "cover_thumbnail",
                            "image_alt",
                            "image_credit",
                            "image_source_url",
                            "image_license",
                            "image_source_id",
                            "image_kind",
                        ]
                    )
                TopicLog.objects.create(
                    topic=topic,
                    category=category,
                    run_date=run_date,
                )
        except Exception as exc:
            for name in written_names:
                post.cover_image.storage.delete(name)
            raise CommandError(f"The article could not be saved: {exc}") from exc

        self.stdout.write(
            self.style.SUCCESS(
                f"Created {post.get_absolute_url()} "
                f"with {post.image_kind or 'no'} cover "
                f"(id={post.image_source_id or 'none'})."
            )
        )

    def _topic_for_date(self, category_name, run_date):
        topics = (
            f"Understanding {category_name}",
            f"{category_name} trends to watch",
            f"A practical {category_name} guide",
        )
        return topics[(run_date - date(2000, 1, 1)).days % len(topics)]

    def _article_body(self, topic, category_name):
        return (
            f"# {topic}\n\n"
            f"{topic} is an important topic in {category_name}. "
            "This brief Fieldnotes guide introduces the main ideas, practical context, "
            "and questions to consider before making a decision.\n\n"
            "## Key considerations\n\n"
            "Start with the fundamentals, compare reliable sources, and keep the scope "
            "of the topic clear. Evidence and clear assumptions make the subject easier "
            "to evaluate.\n\n"
            "## Practical next steps\n\n"
            "Use one small, measurable step to apply what you learn, then review the "
            "result and adjust based on evidence."
        )
