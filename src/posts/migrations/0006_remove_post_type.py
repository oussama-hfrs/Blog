from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0005_convert_story_posts_to_articles"),
    ]

    operations = [
        migrations.RemoveField(
            model_name="post",
            name="post_type",
        ),
    ]
