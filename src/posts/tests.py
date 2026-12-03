from datetime import timedelta
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import RequestFactory, TestCase, override_settings
from django.utils import timezone
from django.views.defaults import server_error

from .models import Category, Post, Tag
from .services import estimate_reading_time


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

    def test_reading_time_rounds_up_and_rejects_invalid_speed(self):
        self.assertEqual(estimate_reading_time("one two three"), 1)
        self.assertEqual(estimate_reading_time("word " * 221), 2)
        with self.assertRaises(ValueError):
            estimate_reading_time("words", words_per_minute=0)


class PublicPostViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user(
            username="writer",
            password="test-password",
        )
        cls.category = Category.objects.create(name="Engineering")
        cls.tag = Tag.objects.create(name="Django")
        cls.post = Post.objects.create(
            title="A Published Story",
            body="A searchable phrase in the story.",
            excerpt="A short introduction.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
        )
        cls.post.categories.add(cls.category)
        cls.post.tags.add(cls.tag)
        cls.draft = Post.objects.create(
            title="A Private Draft",
            body="This should remain private.",
            author=cls.author,
        )
        cls.removed = Post.objects.create(
            title="A Removed Post",
            body="This should not be public.",
            author=cls.author,
            status=Post.Status.REMOVED,
            removed_reason="Reported",
        )

    def test_home_and_detail_only_show_published_posts(self):
        home = self.client.get("/")
        detail = self.client.get(f"/{self.post.slug}/")
        draft = self.client.get(f"/{self.draft.slug}/")

        self.assertContains(home, "A Published Story")
        self.assertNotContains(home, "A Private Draft")
        self.assertNotContains(home, "A Removed Post")
        self.assertContains(detail, "A searchable phrase in the story.")
        self.assertEqual(draft.status_code, 404)
        self.assertEqual(
            self.client.get(self.removed.get_absolute_url()).status_code, 404
        )

    def test_type_page_lists_only_the_requested_type(self):
        story = Post.objects.create(
            title="An Actual Story",
            body="A story body.",
            author=self.author,
            post_type=Post.PostType.STORY,
            status=Post.Status.PUBLISHED,
        )

        response = self.client.get("/types/story/")

        self.assertContains(response, story.title)
        self.assertNotContains(response, self.post.title)
        self.assertEqual(self.client.get("/types/unknown/").status_code, 404)

    def test_category_tag_and_author_pages_list_published_posts(self):
        category = self.client.get(f"/categories/{self.category.slug}/")
        tag = self.client.get(f"/tags/{self.tag.slug}/")
        author = self.client.get(f"/authors/{self.author.username}/")

        for response in (category, tag, author):
            self.assertContains(response, "A Published Story")
            self.assertNotContains(response, "A Private Draft")

    def test_search_matches_title_and_body_but_not_drafts(self):
        title_results = self.client.get("/search/", {"q": "Published Story"})
        body_results = self.client.get("/search/", {"q": "searchable phrase"})
        draft_results = self.client.get("/search/", {"q": "Private Draft"})

        self.assertContains(title_results, "A Published Story")
        self.assertContains(body_results, "A Published Story")
        self.assertNotContains(draft_results, "A Private Draft")

    def test_markdown_output_is_sanitized(self):
        self.post.body = (
            '<script>alert("unsafe")</script>\n\n**Safe text**\n\n'
            "[External](https://example.test/)"
        )
        self.post.save()

        response = self.client.get(f"/{self.post.slug}/")

        self.assertNotContains(response, "<script>")
        self.assertContains(response, "<strong>Safe text</strong>")
        self.assertContains(response, 'rel="nofollow ugc"', html=False)

    def test_home_query_count_is_constant_as_posts_grow(self):
        with self.assertNumQueries(4):
            self.client.get("/")

        for number in range(12):
            post = Post.objects.create(
                title=f"Additional Story {number}",
                body="Body",
                author=self.author,
                status=Post.Status.PUBLISHED,
            )
            post.categories.add(self.category)
            post.tags.add(self.tag)

        with self.assertNumQueries(4):
            self.client.get("/")

    def test_detail_metadata_canonical_and_article_navigation(self):
        middle_time = timezone.now() - timedelta(days=1)
        self.post.published_at = middle_time
        self.post.save(update_fields=["published_at"])
        older = Post.objects.create(
            title="Older Story",
            body="Older body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=middle_time - timedelta(days=1),
        )
        newer = Post.objects.create(
            title="Newer Story",
            body="Newer body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=middle_time + timedelta(hours=12),
        )

        response = self.client.get(f"/{self.post.slug}/")

        self.assertContains(response, "A short introduction.")
        self.assertContains(response, 'property="og:type" content="article"')
        self.assertContains(
            response,
            f'<link rel="canonical" href="http://testserver/{self.post.slug}/">',
            html=False,
        )
        self.assertContains(response, "1 min read")
        self.assertContains(response, "Older Story")
        self.assertContains(response, "Newer Story")
        self.assertEqual(response.context["previous_post"], older)
        self.assertEqual(response.context["next_post"], newer)

    def test_sitemap_robots_and_rss_only_expose_published_content(self):
        sitemap = self.client.get("/sitemap.xml")
        robots = self.client.get("/robots.txt")
        feed = self.client.get("/feed/")

        self.assertEqual(sitemap.status_code, 200)
        self.assertContains(sitemap, self.post.get_absolute_url())
        self.assertEqual(robots.status_code, 200)
        self.assertEqual(robots["Content-Type"], "text/plain")
        self.assertContains(robots, "Sitemap: http://testserver/sitemap.xml")
        self.assertEqual(feed.status_code, 200)
        self.assertContains(feed, "A Published Story")
        self.assertNotContains(feed, "A Private Draft")
        self.assertNotContains(feed, "A Removed Post")
        self.assertNotContains(sitemap, self.removed.get_absolute_url())

    @override_settings(DEBUG=False)
    def test_custom_404_and_500_templates_render(self):
        not_found = self.client.get("/not-a-real-page/")
        server_failure = server_error(RequestFactory().get("/"))

        self.assertContains(
            not_found,
            "This page wandered off.",
            status_code=404,
        )
        self.assertContains(
            server_failure,
            "We hit a snag.",
            status_code=500,
        )


class SeedDemoCommandTests(TestCase):
    def test_seed_demo_is_idempotent_and_creates_expected_data(self):
        from comments.models import Comment

        output = StringIO()
        call_command("seed_demo", stdout=output)

        self.assertEqual(Post.objects.count(), 15)
        self.assertEqual(
            Post.objects.filter(status=Post.Status.PUBLISHED).count(),
            12,
        )
        self.assertEqual(Category.objects.count(), 3)
        self.assertEqual(Tag.objects.count(), 7)
        self.assertEqual(Comment.objects.count(), 4)
        editor = get_user_model().objects.get(username="demo-editor")
        self.assertTrue(editor.is_staff)
        self.assertFalse(editor.has_usable_password())

        output = StringIO()
        call_command("seed_demo", stdout=output)

        self.assertEqual(Post.objects.count(), 15)
        self.assertEqual(Comment.objects.count(), 4)
        self.assertIn("0 new posts", output.getvalue())
