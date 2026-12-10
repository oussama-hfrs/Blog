from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0010_postviewdaily"),
    ]

    operations = [
        migrations.RenameField(
            model_name="post",
            old_name="image_alt",
            new_name="cover_alt",
        ),
        migrations.AlterField(
            model_name="post",
            name="cover_alt",
            field=models.CharField(
                blank=True,
                help_text="Describe the cover image; leave blank to use the article title.",
                max_length=300,
            ),
        ),
    ]
