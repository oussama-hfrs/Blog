from django.core.management.base import BaseCommand

from posts.image_services import attach_candidate, choose_image
from posts.models import Post


class Command(BaseCommand):
    help = "Dry-run by default; add local covers to auto-generated posts."

    def add_arguments(self, parser):
        parser.add_argument("--apply", action="store_true")

    def handle(self, *args, **options):
        posts = Post.objects.filter(
            is_auto_generated=True,
            cover_image="",
        )
        if not options["apply"]:
            count = posts.count()
            self.stdout.write(
                f"DRY RUN: {count} auto-generated post(s) would be checked."
            )
            return

        changed = 0
        for post in posts:
            category = post.categories.first()
            category_name = category.name if category else "Technology"
            candidate = choose_image(post.title, category_name)
            written_names = attach_candidate(post, candidate, post.title, category_name)
            try:
                post.save(
                    update_fields=[
                        "cover_image",
                        "cover_thumbnail",
                        "cover_alt",
                        "image_credit",
                        "image_source_url",
                        "image_license",
                        "image_source_id",
                        "image_kind",
                    ]
                )
                changed += 1
            except Exception:
                for name in written_names:
                    post.cover_image.storage.delete(name)
                raise
        self.stdout.write(self.style.SUCCESS(f"Backfilled {changed} article cover(s)."))
