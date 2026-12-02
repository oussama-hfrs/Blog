from django.utils.text import slugify


def unique_slug(model, value):
    base_slug = slugify(value) or "post"
    slug = base_slug
    suffix = 2
    while model.objects.filter(slug=slug).exists():
        slug = f"{base_slug}-{suffix}"
        suffix += 1
    return slug
