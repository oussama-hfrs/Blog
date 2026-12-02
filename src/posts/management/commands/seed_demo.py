from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.utils import timezone
from django.utils.text import slugify

from posts.models import Category, Post, Tag

DEMO_POSTS = (
    (
        "The Quiet Art of Finishing",
        "Writing",
        ("Habits", "Creativity"),
    ),
    (
        "Designing a Better Reading Habit",
        "Culture",
        ("Habits", "Reading"),
    ),
    (
        "A Practical Guide to Django QuerySets",
        "Technology",
        ("Django", "Python"),
    ),
    (
        "Small Systems That Make Work Easier",
        "Technology",
        ("Python", "Habits"),
    ),
    (
        "What Makes a Useful Technical Note",
        "Writing",
        ("Writing", "Creativity"),
    ),
    (
        "The Value of a Slower Interface",
        "Culture",
        ("Design", "Reading"),
    ),
    (
        "How to Name Things in a Codebase",
        "Technology",
        ("Python", "Writing"),
    ),
    (
        "A Weekend Project, Carefully Scoped",
        "Technology",
        ("Django", "Creativity"),
    ),
    (
        "Making Space for Deep Work",
        "Culture",
        ("Habits", "Reading"),
    ),
    (
        "Markdown for a Sustainable Writing Practice",
        "Writing",
        ("Writing", "Django"),
    ),
    (
        "A Checklist for Better Code Reviews",
        "Technology",
        ("Python", "Habits"),
    ),
    (
        "The Case for Thoughtful Defaults",
        "Culture",
        ("Design", "Creativity"),
    ),
    (
        "Draft: A New Way to Organize Notes",
        "Writing",
        ("Writing", "Reading"),
    ),
    (
        "Draft: Exploring Lightweight Search",
        "Technology",
        ("Python", "Django"),
    ),
    (
        "Draft: Lessons from a Small Creative Routine",
        "Culture",
        ("Habits", "Creativity"),
    ),
)


class Command(BaseCommand):
    help = "Create repeatable local demo users, posts, taxonomies, and comments."

    def handle(self, *args, **options):
        user_model = get_user_model()
        editor, editor_created = user_model.objects.get_or_create(
            username="demo-editor",
            defaults={
                "email": "demo-editor@example.test",
                "is_staff": True,
            },
        )
        if editor_created:
            editor.set_unusable_password()
            editor.save(update_fields=["password"])

        reader, reader_created = user_model.objects.get_or_create(
            username="demo-reader",
            defaults={"email": "demo-reader@example.test"},
        )
        if reader_created:
            reader.set_unusable_password()
            reader.save(update_fields=["password"])

        categories = {
            name: Category.objects.get_or_create(name=name)[0]
            for name in ("Culture", "Technology", "Writing")
        }
        tags = {
            name: Tag.objects.get_or_create(name=name)[0]
            for name in (
                "Creativity",
                "Design",
                "Django",
                "Habits",
                "Python",
                "Reading",
                "Writing",
            )
        }

        created_posts = 0
        published_posts = []
        now = timezone.now()
        for index, (title, category_name, tag_names) in enumerate(DEMO_POSTS):
            is_published = index < 12
            post, created = Post.objects.get_or_create(
                slug=slugify(title),
                defaults={
                    "title": title,
                    "body": (
                        f"## {title}\n\n"
                        "A practical note on building useful things with care. "
                        "Good work often comes from clear constraints, steady "
                        "attention, and a willingness to improve one small step "
                        "at a time.\n\n"
                        "The ideas here are a starting point for reflection and "
                        "experimentation."
                    ),
                    "excerpt": f"A thoughtful note about {title.lower()}.",
                    "status": (
                        Post.Status.PUBLISHED if is_published else Post.Status.DRAFT
                    ),
                    "published_at": (
                        now - timedelta(days=index + 1) if is_published else None
                    ),
                    "author": editor,
                },
            )
            created_posts += int(created)
            post.categories.set([categories[category_name]])
            post.tags.set([tags[name] for name in tag_names])
            if is_published:
                published_posts.append(post)

        from comments.models import Comment

        created_comments = 0
        for index, post in enumerate(published_posts[:4]):
            _, created = Comment.objects.get_or_create(
                post=post,
                author=reader,
                body=f"Demo reader comment {index + 1}: thanks for sharing this.",
                defaults={"approved": index < 2},
            )
            created_comments += int(created)

        self.stdout.write(
            self.style.SUCCESS(
                "Demo data ready: "
                f"{len(categories)} categories, {len(tags)} tags, "
                f"{created_posts} new posts, {created_comments} new comments. "
                "New demo accounts have unusable passwords; set one locally "
                "with `manage.py changepassword demo-editor` or "
                "`manage.py changepassword demo-reader`."
            )
        )
