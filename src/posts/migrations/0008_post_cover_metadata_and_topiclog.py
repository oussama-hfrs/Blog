import django.db.models.deletion
from django.db import migrations, models

import posts.models


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0007_add_default_categories"),
    ]

    operations = [
        migrations.AddField(
            model_name="post",
            name="cover_thumbnail",
            field=models.ImageField(
                blank=True, upload_to=posts.models.post_cover_upload_to
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="image_alt",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="post",
            name="image_credit",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="post",
            name="image_source_url",
            field=models.URLField(blank=True),
        ),
        migrations.AddField(
            model_name="post",
            name="image_license",
            field=models.CharField(blank=True, max_length=300),
        ),
        migrations.AddField(
            model_name="post",
            name="image_source_id",
            field=models.CharField(blank=True, max_length=300, null=True, unique=True),
        ),
        migrations.AddField(
            model_name="post",
            name="image_kind",
            field=models.CharField(
                blank=True,
                choices=[("stock", "Stock"), ("generated", "Generated")],
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="post",
            name="is_auto_generated",
            field=models.BooleanField(default=False),
        ),
        migrations.CreateModel(
            name="TopicLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("topic", models.CharField(max_length=200)),
                ("run_date", models.DateField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "category",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        to="posts.category",
                    ),
                ),
            ],
            options={
                "constraints": [
                    models.UniqueConstraint(
                        fields=("topic", "run_date"),
                        name="unique_topic_log_topic_date",
                    )
                ],
            },
        ),
    ]
