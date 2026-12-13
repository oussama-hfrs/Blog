from django.db import migrations
from django.utils.text import slugify


def update_post_slugs(apps, schema_editor):
    Post = apps.get_model("posts", "Post")
    database = schema_editor.connection.alias
    used_slugs = set()

    for post in Post.objects.using(database).order_by("pk").only("pk", "title", "slug"):
        base_slug = (slugify(post.title) or "post")[:220]
        slug = base_slug
        suffix = 2
        while slug in used_slugs:
            suffix_text = f"-{suffix}"
            slug = f"{base_slug[: 220 - len(suffix_text)]}{suffix_text}"
            suffix += 1

        used_slugs.add(slug)
        if post.slug != slug:
            Post.objects.using(database).filter(pk=post.pk).update(slug=slug)


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0012_post_language"),
    ]

    operations = [
        migrations.RunPython(update_post_slugs, migrations.RunPython.noop),
    ]
