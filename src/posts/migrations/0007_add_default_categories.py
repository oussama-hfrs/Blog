from django.db import migrations
from django.utils.text import slugify


DEFAULT_CATEGORIES = (
    ("Technology", "Technology, software, and digital innovation."),
    ("Programming", "Programming languages, tools, and software development."),
    ("Artificial Intelligence", "AI, machine learning, and intelligent systems."),
    ("Science", "Scientific discoveries, research, and ideas."),
    ("Health and Wellness", "Health, fitness, and personal wellbeing."),
    ("Business", "Business strategy, management, and organizations."),
    ("Finance", "Money, investing, accounting, and economics."),
    ("Education", "Learning, teaching, schools, and training."),
    ("Travel", "Destinations, journeys, and travel experiences."),
    ("Food and Cooking", "Recipes, cooking, and food culture."),
    ("Lifestyle", "Everyday living, habits, and routines."),
    ("Culture and Arts", "Arts, culture, media, and creative expression."),
    ("Sports", "Sport, fitness competition, and athletic events."),
    ("Personal Development", "Growth, productivity, and life skills."),
    ("Opinion", "Commentary and perspectives."),
)


def add_default_categories(apps, schema_editor):
    Category = apps.get_model("posts", "Category")
    for name, description in DEFAULT_CATEGORIES:
        if Category.objects.filter(name__iexact=name).exists():
            continue

        base_slug = slugify(name) or "category"
        slug = base_slug
        suffix = 2
        while Category.objects.filter(slug=slug).exists():
            slug = f"{base_slug}-{suffix}"
            suffix += 1

        Category.objects.create(name=name, slug=slug, description=description)


def keep_categories_on_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("posts", "0006_remove_post_type"),
    ]

    operations = [
        migrations.RunPython(add_default_categories, keep_categories_on_reverse),
    ]
