from django.db import migrations


def convert_story_posts(apps, schema_editor):
    Post = apps.get_model("posts", "Post")
    Post.objects.filter(post_type="story").update(post_type="article")


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0004_post_view_count"),
    ]

    operations = [
        migrations.RunPython(convert_story_posts, migrations.RunPython.noop),
    ]
