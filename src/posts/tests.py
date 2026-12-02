from django.contrib.auth import get_user_model
from django.test import TestCase

from .models import Category, Post, Tag


class PostModelTests(TestCase):
    def setUp(self):
        self.author = get_user_model().objects.create_user(
            username="author",
            password="test-password",
        )

    def test_post_generates_unique_slug_and_publish_timestamp(self):
        first = Post.objects.create(
            title="A Useful Guide",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        second = Post.objects.create(
            title="A Useful Guide",
            body="Body",
            author=self.author,
        )

        self.assertEqual(first.slug, "a-useful-guide")
        self.assertEqual(second.slug, "a-useful-guide-2")
        self.assertIsNotNone(first.published_at)
        self.assertIsNone(second.published_at)

    def test_category_and_tag_generate_slugs(self):
        category = Category.objects.create(name="Web Development")
        tag = Tag.objects.create(name="Django Tips")

        self.assertEqual(category.slug, "web-development")
        self.assertEqual(tag.slug, "django-tips")
