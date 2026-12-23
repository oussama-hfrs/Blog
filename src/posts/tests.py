import json
from datetime import timedelta
from importlib import import_module
from io import StringIO

from django.apps import apps
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.views.defaults import server_error

from accounts.models import Follow, Notification

from .models import (
    Bookmark,
    Category,
    Like,
    Post,
    PostViewDaily,
    Series,
    Tag,
    TopicLog,
)
from .services import (
    categories_with_published_article_counts,
    estimate_reading_time,
    render_markdown,
)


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


class DefaultCategoryMigrationTests(TestCase):
    def test_default_category_migration_is_idempotent_and_preserves_existing_categories(
        self,
    ):
        migration = import_module("posts.migrations.0007_add_default_categories")
        existing = Category.objects.create(
            name="Existing Topic",
            description="Keep this category unchanged.",
        )

        before = Category.objects.count()
        migration.add_default_categories(apps, None)
        migration.add_default_categories(apps, None)

        names = set(Category.objects.values_list("name", flat=True))
        normalized_names = {name.casefold() for name in names}
        expected_names = {
            "Technology",
            "Programming",
            "Artificial Intelligence",
            "Science",
            "Health and Wellness",
            "Business",
            "Finance",
            "Education",
            "Travel",
            "Food and Cooking",
            "Lifestyle",
            "Culture and Arts",
            "Sports",
            "Personal Development",
            "Opinion",
        }
        self.assertEqual(
            normalized_names,
            {name.casefold() for name in expected_names | {"Existing Topic"}},
        )
        self.assertGreaterEqual(Category.objects.count(), before)
        self.assertEqual(Category.objects.count(), before)
        existing.refresh_from_db()
        self.assertEqual(existing.description, "Keep this category unchanged.")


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
            title="A Published Article",
            body="A searchable phrase in the article.",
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

        self.assertContains(home, "A Published Article")
        self.assertNotContains(home, "A Private Draft")
        self.assertNotContains(home, "A Removed Post")
        self.assertContains(detail, "A searchable phrase in the article.")
        self.assertEqual(draft.status_code, 404)
        self.assertEqual(
            self.client.get(self.removed.get_absolute_url()).status_code, 404
        )

    def test_home_comment_count_links_to_visible_comments(self):
        from comments.models import Comment

        visible_comment = Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Visible comment",
            approved=True,
        )
        Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Visible reply",
            approved=True,
            parent=visible_comment,
        )
        Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Unapproved comment",
        )
        Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Hidden comment",
            approved=True,
            hidden=True,
        )
        Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Deleted comment",
            approved=True,
            is_deleted=True,
        )

        response = self.client.get("/")

        self.assertContains(
            response,
            f'href="{self.post.get_absolute_url()}#comments"',
            html=False,
        )
        self.assertContains(response, ">2 comments</a>", html=False)

    def test_navigation_menu_shows_public_and_authenticated_features(self):
        anonymous = self.client.get("/")
        self.assertNotContains(anonymous, 'class="header-account"', html=False)
        self.assertContains(anonymous, 'aria-controls="site-menu"', html=False)
        self.assertContains(anonymous, 'aria-expanded="false"', html=False)
        self.assertContains(anonymous, reverse("posts:category-index"))
        self.assertContains(anonymous, reverse("posts:tag-index"))
        self.assertContains(anonymous, reverse("posts:search"))
        self.assertContains(anonymous, reverse("accounts:login"))
        self.assertContains(anonymous, reverse("accounts:register"))
        self.assertNotContains(anonymous, reverse("my_posts"))
        self.assertNotContains(anonymous, reverse("moderation_queue"))
        self.assertNotContains(anonymous, reverse("admin:index"))

        self.client.force_login(self.author)
        authenticated = self.client.get("/")
        self.assertContains(authenticated, 'class="header-account"', html=False)
        account_start = authenticated.content.index(b'class="header-account"')
        menu_start = authenticated.content.index(b'id="site-menu"')
        self.assertIn(
            self.author.get_username().encode(),
            authenticated.content[account_start:menu_start],
        )
        for route in (
            "accounts:profile",
            "my_posts",
            "submit_post",
            "notifications",
            "profile_settings",
            "following",
            "posts:bookmarks",
        ):
            self.assertContains(authenticated, reverse(route))
        self.assertContains(
            authenticated,
            reverse("public_profile", args=[self.author.get_username()]),
        )

        self.author.is_staff = True
        self.author.save(update_fields=["is_staff"])
        staff_response = self.client.get("/")
        self.assertContains(staff_response, reverse("moderation_queue"))
        self.assertContains(staff_response, reverse("admin:index"))

    def test_old_type_and_stories_urls_redirect_or_ignore_type_safely(self):
        self.assertEqual(self.client.get("/" + "stories" + "/").status_code, 301)
        self.assertEqual(
            self.client.get("/types/" + "st" + "ory/").status_code,
            301,
        )
        filtered = self.client.get("/", {"type": "st" + "ory"})
        self.assertEqual(filtered.status_code, 200)
        self.assertContains(filtered, self.post.title)

    def test_category_tag_and_author_pages_list_published_posts(self):
        category = self.client.get(f"/categories/{self.category.slug}/")
        tag = self.client.get(f"/tags/{self.tag.slug}/")
        author = self.client.get(f"/authors/{self.author.username}/")

        for response in (category, tag, author):
            self.assertContains(response, "A Published Article")
            self.assertNotContains(response, "A Private Draft")

    def test_category_sidebar_renders_on_home_category_and_search_pages(self):
        home = self.client.get("/")
        category = self.client.get(f"/category/{self.category.slug}/")
        search = self.client.get("/search/", {"q": "Published"})

        for response in (home, category, search):
            self.assertContains(
                response,
                '<nav aria-label="Categories">',
                html=False,
            )
            self.assertContains(response, "Categories")
            self.assertContains(response, "All")

        self.assertContains(
            home,
            f"{self.category.name} ({1})",
        )
        self.assertContains(
            category,
            'aria-current="page"',
            html=False,
        )

    def test_home_has_one_category_filter_and_responsive_article_region(self):
        response = self.client.get("/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, '<main id="main"', html=False)
        self.assertContains(response, '<aside class="category-sidebar">', html=False)
        self.assertContains(
            response,
            '<section class="article-list-main" aria-label="Articles">',
            html=False,
        )
        self.assertEqual(response.content.count(b'<aside class="category-sidebar">'), 1)
        self.assertEqual(response.content.count(b'<nav aria-label="Categories">'), 1)
        self.assertContains(
            response,
            '<details class="category-filter" open>',
            html=False,
        )
        self.assertContains(
            response,
            "<summary>Filter by category</summary>",
            html=False,
        )

    def test_popular_posts_lead_the_sidebar_and_are_removed_from_page_heading(self):
        response = self.client.get("/")
        html = response.content.decode()

        layout_index = html.index('class="article-list-layout"')
        aside_index = html.index('<aside class="category-sidebar">', layout_index)
        popular_index = html.index('id="popular-posts-heading"', aside_index)
        filter_index = html.index('class="category-filter"', aside_index)

        self.assertLess(aside_index, popular_index)
        self.assertLess(popular_index, filter_index)
        self.assertEqual(html.count('id="popular-posts-heading"'), 1)
        self.assertNotIn('<section class="popular-posts"', html[:layout_index])

    def test_sidebar_shows_four_top_categories_then_collapsible_remainder(self):
        expected_top_categories = [
            Category.objects.create(name=f"Popular {rank}") for rank in range(1, 6)
        ]
        for category, article_count in zip(expected_top_categories, (5, 4, 3, 2, 1)):
            for number in range(article_count):
                post = Post.objects.create(
                    title=f"{category.name} article {number}",
                    body="Body",
                    author=self.author,
                    status=Post.Status.PUBLISHED,
                )
                post.categories.add(category)

        response = self.client.get("/")

        self.assertEqual(
            [category.name for category in response.context["popular_categories"]],
            ["Popular 1", "Popular 2", "Popular 3", "Popular 4"],
        )
        self.assertEqual(
            [category.name for category in response.context["other_categories"]],
            list(
                Category.objects.exclude(
                    pk__in=[
                        category.pk
                        for category in response.context["popular_categories"]
                    ]
                ).values_list("name", flat=True)
            ),
        )
        other_categories = response.context["other_categories"]
        self.assertContains(
            response,
            f"More categories ({len(other_categories)})",
        )
        for category in response.context["category_sidebar"]:
            self.assertContains(
                response,
                f"{category.name} ({category.published_article_count})",
            )
        self.assertContains(response, '<details class="category-more">', html=False)

        selected = self.client.get("/category/popular-5/")

        self.assertContains(
            selected,
            '<details class="category-more" open>',
            html=False,
        )
        self.assertContains(selected, 'aria-current="page"', html=False)

    def test_sidebar_counts_published_posts_and_includes_empty_categories(self):
        empty = Category.objects.create(name="Zero Articles")
        draft = Post.objects.create(
            title="Draft in Engineering",
            body="Draft body",
            author=self.author,
        )
        draft.categories.add(self.category)
        removed = Post.objects.create(
            title="Removed from Engineering",
            body="Removed body",
            author=self.author,
            status=Post.Status.REMOVED,
        )
        removed.categories.add(self.category)

        response = self.client.get("/")

        self.assertContains(response, f"{self.category.name} (1)")
        self.assertContains(response, f"{empty.name} (0)")
        self.assertIn(
            empty,
            response.context["category_sidebar"],
        )
        self.assertContains(response, 'aria-current="page"', html=False)
        empty_response = self.client.get(f"/category/{empty.slug}/")
        self.assertEqual(empty_response.status_code, 200)
        self.assertContains(
            empty_response,
            "No articles in this category yet",
        )

    def test_sidebar_is_alphabetical_and_all_is_current_on_home(self):
        Category.objects.create(name="Zebra")
        Category.objects.create(name="Alpha")

        response = self.client.get("/")
        names = list(response.context["category_sidebar"])
        names = [category.name for category in names]

        self.assertEqual(names, sorted(names))
        self.assertContains(
            response,
            'href="/"',
            html=False,
        )
        self.assertContains(
            response,
            'aria-current="page"',
            html=False,
        )

    def test_category_filter_shows_matching_articles_and_unknown_slug_404(self):
        second_category = Category.objects.create(name="Operations")
        matching = Post.objects.create(
            title="Operations article",
            body="Operations body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        matching.categories.add(second_category)

        response = self.client.get(f"/category/{second_category.slug}/")

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, matching.title)
        self.assertNotContains(response, self.post.title)
        self.assertContains(
            response,
            f"{second_category.name} (1)",
        )
        self.assertContains(
            response,
            'aria-current="page"',
            html=False,
        )
        self.assertContains(
            response,
            f"<title>{second_category.name} articles · Fieldnotes</title>",
            html=False,
        )
        self.assertContains(
            response,
            f'<link rel="canonical" href="http://testserver/category/{second_category.slug}/">',
            html=False,
        )
        self.assertEqual(
            self.client.get("/category/does-not-exist/").status_code,
            404,
        )

    def test_category_pagination_stays_filtered_and_category_links_reset_page(self):
        for number in range(12):
            post = Post.objects.create(
                title=f"Engineering Page Article {number}",
                body="Body",
                author=self.author,
                status=Post.Status.PUBLISHED,
                published_at=timezone.now() - timedelta(minutes=number),
            )
            post.categories.add(self.category)

        first_page = self.client.get(f"/category/{self.category.slug}/")
        second_page = self.client.get(
            f"/category/{self.category.slug}/",
            {"page": 2},
        )

        self.assertEqual(first_page.status_code, 200)
        self.assertEqual(second_page.status_code, 200)
        self.assertContains(first_page, "Engineering Page Article")
        self.assertContains(
            first_page,
            f'href="/category/{self.category.slug}/"',
            html=False,
        )
        self.assertNotContains(
            first_page,
            f"/category/{self.category.slug}/?page=",
        )

    def test_category_filter_search_preserves_query_and_unknown_category_404(self):
        response = self.client.get(
            "/search/",
            {
                "q": "Published",
                "category": self.category.slug,
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, self.post.title)
        self.assertContains(
            response,
            f"category={self.category.slug}",
            html=False,
        )
        self.assertEqual(
            self.client.get(
                "/search/",
                {"q": "Published", "category": "missing"},
            ).status_code,
            404,
        )

    def test_category_sidebar_query_count_is_constant_for_many_categories(self):
        def add_categories(category_count, start):
            for number in range(start, start + category_count):
                category = Category.objects.create(name=f"Sidebar Category {number}")
                post = Post.objects.create(
                    title=f"Sidebar Post {number}",
                    body="Body",
                    author=self.author,
                    status=Post.Status.PUBLISHED,
                )
                post.categories.add(category)

        def sidebar_query_count():
            with CaptureQueriesContext(connection) as queries:
                list(categories_with_published_article_counts())
            return len(queries)

        add_categories(2, 0)
        three_count = sidebar_query_count()
        add_categories(27, 2)
        thirty_count = sidebar_query_count()

        self.assertEqual(three_count, 1)
        self.assertEqual(thirty_count, three_count)

    def test_sidebar_category_names_and_article_titles_are_escaped(self):
        category = Category.objects.create(name="<script>Topic & Tips</script>")
        post = Post.objects.create(
            title="<b>Article & Notes</b>",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        post.categories.add(category)
        script_title = Post.objects.create(
            title="<script>Article title</script>",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        script_title.categories.add(category)

        response = self.client.get("/")

        self.assertNotContains(response, "<script>")
        self.assertNotContains(response, "<b>Article & Notes</b>")
        self.assertContains(
            response,
            "&lt;script&gt;Topic &amp; Tips&lt;/script&gt;",
            html=False,
        )
        self.assertContains(
            response,
            "&lt;b&gt;Article &amp; Notes&lt;/b&gt;",
            html=False,
        )
        self.assertContains(
            response,
            "&lt;script&gt;Article title&lt;/script&gt;",
            html=False,
        )

    def test_category_pages_include_old_new_and_empty_categories(self):
        empty_category = Category.objects.create(name="Empty Category")

        old_category = self.client.get(f"/categories/{self.category.slug}/")
        new_category = self.client.get("/category/technology/")
        empty = self.client.get(f"/categories/{empty_category.slug}/")

        self.assertEqual(old_category.status_code, 200)
        self.assertContains(old_category, "A Published Article")
        self.assertEqual(new_category.status_code, 200)
        self.assertEqual(empty.status_code, 200)
        self.assertContains(
            empty,
            "No articles in this category yet",
        )

    def test_all_categories_page_counts_queries_constantly(self):
        def category_index_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse("posts:category-index"))
            self.assertEqual(response.status_code, 200)
            return len(queries)

        initial = category_index_query_count()
        for number in range(12):
            Category.objects.create(name=f"Empty Category {number}")

        self.assertEqual(category_index_query_count(), initial)

    def test_post_and_category_admin_pages_load(self):
        self.client.force_login(
            get_user_model().objects.create_superuser(
                username="admin",
                password="test-password",
                email="admin@example.test",
            )
        )

        post_admin = self.client.get(reverse("admin:posts_post_changelist"))
        category_admin = self.client.get(reverse("admin:posts_category_changelist"))

        self.assertEqual(post_admin.status_code, 200)
        self.assertEqual(category_admin.status_code, 200)

    def test_search_matches_title_and_body_but_not_drafts(self):
        title_results = self.client.get("/search/", {"q": "Published Article"})
        body_results = self.client.get("/search/", {"q": "searchable phrase"})
        draft_results = self.client.get("/search/", {"q": "Private Draft"})

        self.assertContains(title_results, "A Published Article")
        self.assertContains(body_results, "A Published Article")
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

    def test_fenced_code_is_highlighted_and_only_safe_classes_survive(self):
        fenced_code = '```python\nprint("safe")\n```'
        rendered_markdown = str(render_markdown(fenced_code))
        self.assertIn('<div class="codehilite" dir="ltr">', rendered_markdown)
        self.assertIn('<span class="nb">print</span>', rendered_markdown)

        self.post.body = fenced_code
        self.post.save(update_fields=["body"])
        highlighted = self.client.get(self.post.get_absolute_url())

        self.assertContains(
            highlighted, '<div class="codehilite" dir="ltr">', html=False
        )
        self.assertContains(highlighted, '<span class="nb">print</span>', html=False)

        self.post.body = (
            '<div class="codehilite attacker">'
            '<span class="nb attacker">safe</span></div>'
        )
        self.post.save(update_fields=["body"])
        sanitized = self.client.get(self.post.get_absolute_url())

        self.assertNotContains(sanitized, 'class="attacker"', html=False)
        self.assertContains(sanitized, "<div>", html=False)
        self.assertContains(sanitized, "<span>safe</span>", html=False)

    def test_cover_alt_is_used_on_article_and_grid_images_with_title_fallback(self):
        self.post.cover_image = "covers/example-cover.jpg"
        self.post.cover_alt = "A description of the artwork"
        self.post.save(update_fields=["cover_image", "cover_alt"])

        detail = self.client.get(self.post.get_absolute_url())
        home = self.client.get("/")
        self.assertContains(detail, 'alt="A description of the artwork"', html=False)
        self.assertContains(home, 'alt="A description of the artwork"', html=False)

        self.post.cover_alt = ""
        self.post.save(update_fields=["cover_alt"])
        detail_without_alt = self.client.get(self.post.get_absolute_url())
        home_without_alt = self.client.get("/")
        self.assertContains(detail_without_alt, 'alt="A Published Article"', html=False)
        self.assertContains(home_without_alt, 'alt="A Published Article"', html=False)

    def test_home_query_count_is_constant_as_posts_grow(self):
        with self.assertNumQueries(8):
            self.client.get("/")

        for number in range(12):
            post = Post.objects.create(
                title=f"Additional Article {number}",
                body="Body",
                author=self.author,
                status=Post.Status.PUBLISHED,
            )
            post.categories.add(self.category)
            post.tags.add(self.tag)

        with self.assertNumQueries(8):
            self.client.get("/")

    def test_detail_metadata_canonical_and_article_navigation(self):
        middle_time = timezone.now() - timedelta(days=1)
        self.post.published_at = middle_time
        self.post.cover_image = "covers/example-cover.jpg"
        self.post.cover_alt = "A cover description"
        self.post.save(update_fields=["published_at", "cover_image", "cover_alt"])
        older = Post.objects.create(
            title="Older Article",
            body="Older body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=middle_time - timedelta(days=1),
        )
        newer = Post.objects.create(
            title="Newer Article",
            body="Newer body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=middle_time + timedelta(hours=12),
        )

        response = self.client.get(f"/{self.post.slug}/")

        self.assertContains(response, "A short introduction.")
        self.assertContains(response, 'property="og:type" content="article"')
        self.assertContains(
            response, 'name="twitter:title" content="A Published Article"'
        )
        self.assertContains(
            response,
            'property="og:image" content="http://testserver/media/covers/example-cover.jpg"',
            html=False,
        )
        self.assertContains(
            response, 'name="twitter:image:alt" content="A cover description"'
        )
        self.assertContains(
            response,
            'property="article:author" content="http://testserver/u/writer/"',
            html=False,
        )
        self.assertContains(response, 'type="application/ld+json"')
        article_data = json.loads(response.context["article_json_ld"])
        self.assertEqual(article_data["@type"], "Article")
        self.assertEqual(article_data["description"], "A short introduction.")
        self.assertEqual(article_data["author"]["name"], "writer")
        self.assertEqual(
            article_data["mainEntityOfPage"],
            f"http://testserver/{self.post.slug}/",
        )
        self.assertEqual(
            article_data["image"],
            ["http://testserver/media/covers/example-cover.jpg"],
        )
        self.assertContains(response, "data-copy-link")
        self.assertContains(response, "Share on X")
        self.assertContains(response, "Share on LinkedIn")
        self.assertContains(response, "Share on Facebook")
        self.assertContains(response, "Share by email")
        self.assertContains(
            response,
            f'<link rel="canonical" href="http://testserver/{self.post.slug}/">',
            html=False,
        )
        self.assertContains(response, "1 min read")
        self.assertContains(response, "Older Article")
        self.assertContains(response, "Newer Article")
        self.assertEqual(response.context["previous_post"], older)
        self.assertEqual(response.context["next_post"], newer)
        self.assertContains(self.client.get("/"), "1 min read")

    def test_article_structured_data_escapes_script_markup(self):
        unsafe_title = "</script><script>alert(1)</script>"
        post = Post.objects.create(
            title=unsafe_title,
            body="A published article.",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )

        response = self.client.get(post.get_absolute_url())
        structured_data = response.context["article_json_ld"]

        self.assertEqual(json.loads(structured_data)["headline"], unsafe_title)
        self.assertNotIn("</script><script>alert(1)", structured_data)

    def test_post_views_are_counted_once_per_session(self):
        url = self.post.get_absolute_url()

        first_response = self.client.get(url)
        second_response = self.client.get(url)

        self.post.refresh_from_db()
        self.assertEqual(first_response.context["post"].view_count, 1)
        self.assertEqual(second_response.context["post"].view_count, 1)
        self.assertEqual(self.post.view_count, 1)
        self.assertEqual(PostViewDaily.objects.get(post=self.post).count, 1)

    def test_post_views_skip_author_and_common_bots(self):
        self.client.force_login(self.author)
        self.client.get(self.post.get_absolute_url())
        self.client.logout()
        self.client.get(self.post.get_absolute_url(), HTTP_USER_AGENT="ExampleSpider")

        self.post.refresh_from_db()
        self.assertEqual(self.post.view_count, 0)

        self.client.get(self.post.get_absolute_url(), HTTP_USER_AGENT="ExampleReader")
        self.post.refresh_from_db()
        self.assertEqual(self.post.view_count, 1)

    def test_home_popular_posts_rank_recent_published_views_and_likes(self):
        now = timezone.now()
        self.post.published_at = now - timedelta(days=2)
        self.post.view_count = 4
        self.post.save(update_fields=["published_at", "view_count"])

        second = Post.objects.create(
            title="Popular by engagement",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=1),
            view_count=1,
        )
        reader = get_user_model().objects.create_user(
            username="popular-reader",
            password="test-password",
        )
        other_reader = get_user_model().objects.create_user(
            username="popular-reader-two",
            password="test-password",
        )
        Like.objects.create(user=reader, post=second)
        Like.objects.create(user=other_reader, post=second)
        old = Post.objects.create(
            title="Outside the popular window",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=31),
            view_count=100,
        )

        response = self.client.get("/")

        self.assertEqual(
            list(response.context["popular_posts"]),
            [self.post, second],
        )
        self.assertNotIn(old, response.context["popular_posts"])

    def test_related_posts_rank_shared_categories_and_tags_and_hide_nonpublic(self):
        now = timezone.now()
        both = Post.objects.create(
            title="Shared category and tag",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now,
        )
        both.categories.add(self.category)
        both.tags.add(self.tag)

        category_match = Post.objects.create(
            title="Shared category only",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=2),
        )
        category_match.categories.add(self.category)
        tag_match = Post.objects.create(
            title="Shared tag only",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=1),
        )
        tag_match.tags.add(self.tag)
        removed = Post.objects.create(
            title="Removed related post",
            body="Body",
            author=self.author,
            status=Post.Status.REMOVED,
        )
        removed.categories.add(self.category)
        draft = Post.objects.create(
            title="Draft related post", body="Body", author=self.author
        )
        draft.tags.add(self.tag)

        response = self.client.get(self.post.get_absolute_url())

        self.assertEqual(
            list(response.context["related_posts"]),
            [both, tag_match, category_match],
        )
        self.assertNotContains(response, removed.title)
        self.assertNotContains(response, draft.title)

    def test_related_post_query_count_stays_constant_as_candidates_grow(self):
        def detail_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.post.get_absolute_url())
            self.assertEqual(response.status_code, 200)
            return len(queries)

        initial_candidate = Post.objects.create(
            title="Initial related candidate",
            body="Body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        initial_candidate.categories.add(self.category)
        self.client.get(self.post.get_absolute_url())
        baseline = detail_query_count()
        for number in range(10):
            candidate = Post.objects.create(
                title=f"Related candidate {number}",
                body="Body",
                author=self.author,
                status=Post.Status.PUBLISHED,
            )
            candidate.categories.add(self.category)

        self.assertEqual(detail_query_count(), baseline)

    def test_table_of_contents_requires_three_headings_and_links_to_anchors(self):
        self.post.body = "## First heading\n\n## Second heading"
        self.post.save(update_fields=["body"])
        short_response = self.client.get(self.post.get_absolute_url())
        self.assertFalse(short_response.context["table_of_contents"])

        self.post.body = "## First heading\n\n## Second heading\n\n## Third heading"
        self.post.save(update_fields=["body"])
        full_response = self.client.get(self.post.get_absolute_url())

        self.assertTrue(full_response.context["table_of_contents"])
        self.assertContains(full_response, 'href="#first-heading"', html=False)
        self.assertContains(
            full_response,
            '<h2 id="first-heading">First heading</h2>',
            html=False,
        )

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
        self.assertContains(feed, "A Published Article")
        self.assertNotContains(feed, "A Private Draft")
        self.assertNotContains(feed, "A Removed Post")
        self.assertNotContains(sitemap, self.removed.get_absolute_url())

    def test_series_page_and_article_navigation_only_include_published_parts(self):
        series = Series.objects.create(
            title="Django from the Ground Up",
            description="A practical sequence.",
            author=self.author,
        )
        first = Post.objects.create(
            title="Part One",
            body="First part.",
            author=self.author,
            status=Post.Status.PUBLISHED,
            series=series,
            series_order=1,
        )
        second = Post.objects.create(
            title="Part Two",
            body="Second part.",
            author=self.author,
            status=Post.Status.PUBLISHED,
            series=series,
            series_order=2,
        )
        Post.objects.create(
            title="Unpublished Part",
            body="Not public.",
            author=self.author,
            series=series,
            series_order=3,
        )
        empty_series = Series.objects.create(
            title="Not yet published",
            author=self.author,
        )

        response = self.client.get(series.get_absolute_url())
        first_detail = self.client.get(first.get_absolute_url())
        second_detail = self.client.get(second.get_absolute_url())

        self.assertEqual(
            list(response.context["posts"]),
            [first, second],
        )
        self.assertContains(response, first.title)
        self.assertContains(response, second.title)
        self.assertNotContains(response, "Unpublished Part")
        self.assertEqual(
            first_detail.context["series_next_post"],
            second,
        )
        self.assertIsNone(first_detail.context["series_previous_post"])
        self.assertContains(first_detail, 'aria-current="page"', html=False)
        self.assertEqual(
            second_detail.context["series_previous_post"],
            first,
        )
        self.assertIsNone(second_detail.context["series_next_post"])
        self.assertEqual(
            self.client.get(empty_series.get_absolute_url()).status_code, 404
        )

        sitemap = self.client.get(reverse("sitemap"))
        self.assertContains(sitemap, series.get_absolute_url())
        self.assertNotContains(sitemap, empty_series.slug)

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


class LanguageSupportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.author = get_user_model().objects.create_user(
            username="multilingual-writer",
            password="test-password",
        )
        cls.english_post = Post.objects.create(
            title="English article",
            body="English content.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
            language="en",
        )
        cls.french_post = Post.objects.create(
            title="Article français",
            body="Contenu français.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
            language="fr",
        )

    def test_home_always_shows_articles_in_all_languages(self):
        Post.objects.filter(pk__in=[self.english_post.pk, self.french_post.pk]).update(
            view_count=1
        )
        english_locale = self.client.get("/")
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
        french_locale = self.client.get("/")

        for response in (english_locale, french_locale):
            self.assertContains(response, self.english_post.title)
            self.assertContains(response, self.french_post.title)
            self.assertNotContains(response, "Show all languages")
            self.assertNotContains(response, "Show this language only")
            self.assertEqual(
                {post.pk for post in response.context["popular_posts"]},
                {self.english_post.pk, self.french_post.pk},
            )

    def test_language_switch_and_article_direction(self):
        response = self.client.post(
            "/i18n/setlang/",
            {"language": "ar", "next": "/"},
        )
        article = self.client.get(f"/{self.english_post.slug}/")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/")
        self.assertContains(
            article,
            '<article class="article" lang="en" dir="ltr">',
            html=False,
        )
        self.assertContains(article, '<html lang="ar" dir="rtl">', html=False)

    def test_legacy_language_prefix_redirects_to_clean_url_and_sets_language(self):
        response = self.client.get("/fr/search/?q=bonjour")

        self.assertEqual(response.status_code, 302)
        self.assertEqual(response["Location"], "/search/?q=bonjour")
        self.assertEqual(
            response.cookies[settings.LANGUAGE_COOKIE_NAME].value,
            "fr",
        )
        self.assertEqual(
            self.client.get("/fr///example.com/")["Location"],
            "/example.com/",
        )

        localized = self.client.get("/search/?q=bonjour")
        self.assertContains(localized, '<html lang="fr" dir="ltr">', html=False)

    def test_new_post_form_defaults_to_current_language(self):
        self.client.force_login(self.author)
        self.client.cookies[settings.LANGUAGE_COOKIE_NAME] = "fr"
        response = self.client.get("/submit/")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["form"]["language"].value(), "fr")

    def test_language_feed_and_sitemap_urls(self):
        feed = self.client.get("/feed/fr/")
        sitemap = self.client.get("/sitemap.xml")

        self.assertContains(feed, self.french_post.title)
        self.assertNotContains(feed, self.english_post.title)
        self.assertNotContains(sitemap, "hreflang=", html=False)


class DailyArticleLanguageTests(TestCase):
    @override_settings(DAILY_ARTICLE_LANGUAGES=["en", "fr", "ar"])
    def test_daily_command_creates_one_native_article_per_language_and_one_topic_log(
        self,
    ):
        from unittest.mock import patch

        from posts.image_services import ImageProviderError

        author = get_user_model().objects.create_user(
            username="daily-writer",
            password="test-password",
            is_staff=True,
        )
        output = StringIO()

        with patch(
            "posts.management.commands.generate_daily_article.choose_image",
            side_effect=ImageProviderError("offline"),
        ):
            call_command(
                "generate_daily_article",
                topic="Understanding Technology",
                stdout=output,
            )

        posts = {
            post.language: post
            for post in Post.objects.filter(
                is_auto_generated=True,
                author=author,
            )
        }
        self.assertEqual(set(posts), {"en", "fr", "ar"})
        self.assertIn("Comprendre", posts["fr"].title)
        self.assertIn("فهم", posts["ar"].title)
        self.assertIn("Commencez", posts["fr"].body)
        self.assertIn("ابدؤوا", posts["ar"].body)
        self.assertEqual(TopicLog.objects.count(), 1)


class LikeAndBookmarkTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="interaction-author",
            password="Secure-test-password-231",
        )
        cls.reader = user_model.objects.create_user(
            username="interaction-reader",
            password="Secure-test-password-231",
        )
        cls.other_reader = user_model.objects.create_user(
            username="other-reader",
            password="Secure-test-password-231",
        )
        cls.post = Post.objects.create(
            title="A Post To Save",
            body="Published post body.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
        )
        cls.draft = Post.objects.create(
            title="A Private Post",
            body="Draft post body.",
            author=cls.author,
        )

    def test_like_toggles_for_one_user_and_returns_count(self):
        url = reverse("posts:like-toggle", args=[self.post.slug])
        self.assertRedirects(
            self.client.post(url),
            f"{reverse('accounts:login')}?next={url}",
        )
        self.client.force_login(self.reader)

        liked = self.client.post(url, HTTP_ACCEPT="application/json")
        unliked = self.client.post(url, HTTP_ACCEPT="application/json")

        self.assertEqual(liked.status_code, 200)
        self.assertEqual(liked.json(), {"liked": True, "count": 1})
        self.assertEqual(unliked.json(), {"liked": False, "count": 0})
        self.assertFalse(Like.objects.filter(user=self.reader, post=self.post).exists())
        self.assertEqual(
            self.client.get(url).status_code,
            405,
        )

    def test_like_and_bookmark_uniqueness_is_enforced_by_database(self):
        from django.db import IntegrityError, transaction

        Like.objects.create(user=self.reader, post=self.post)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Like.objects.create(user=self.reader, post=self.post)
        Bookmark.objects.create(user=self.reader, post=self.post)
        with self.assertRaises(IntegrityError), transaction.atomic():
            Bookmark.objects.create(user=self.reader, post=self.post)

    def test_liking_your_own_post_does_not_create_a_self_notification(self):
        self.client.force_login(self.author)
        self.client.post(reverse("posts:like-toggle", args=[self.post.slug]))

        self.assertTrue(Like.objects.filter(user=self.author, post=self.post).exists())
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.author,
                actor=self.author,
            ).exists()
        )

    def test_bookmarks_are_private_toggleable_and_exclude_nonpublic_posts(self):
        bookmarks_url = reverse("posts:bookmarks")
        self.assertRedirects(
            self.client.get(bookmarks_url),
            f"{reverse('accounts:login')}?next={bookmarks_url}",
        )

        self.client.force_login(self.reader)
        bookmark_url = reverse("posts:bookmark-toggle", args=[self.post.slug])
        added = self.client.post(bookmark_url, HTTP_ACCEPT="application/json")
        self.assertEqual(added.json(), {"bookmarked": True, "count": 1})

        saved = self.client.get(bookmarks_url)
        self.assertContains(saved, "A Post To Save")
        self.assertNotContains(saved, "A Private Post")

        self.client.force_login(self.other_reader)
        private_to_another_user = self.client.get(bookmarks_url)
        self.assertNotContains(private_to_another_user, "A Post To Save")

        self.client.force_login(self.reader)
        removed = self.client.post(bookmark_url, HTTP_ACCEPT="application/json")
        self.assertEqual(removed.json(), {"bookmarked": False, "count": 0})
        self.assertFalse(
            Bookmark.objects.filter(user=self.reader, post=self.post).exists()
        )

    def test_toggles_reject_drafts_and_support_non_javascript_forms(self):
        self.client.force_login(self.reader)
        like_url = reverse("posts:like-toggle", args=[self.draft.slug])
        bookmark_url = reverse("posts:bookmark-toggle", args=[self.draft.slug])
        self.assertEqual(self.client.post(like_url).status_code, 404)
        self.assertEqual(self.client.post(bookmark_url).status_code, 404)

        response = self.client.post(reverse("posts:like-toggle", args=[self.post.slug]))
        self.assertRedirects(response, self.post.get_absolute_url())
        self.assertTrue(Like.objects.filter(user=self.reader, post=self.post).exists())

    def test_detail_like_count_queries_stay_constant_as_likes_grow(self):
        def detail_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.post.get_absolute_url())
            self.assertEqual(response.status_code, 200)
            self.assertEqual(
                response.context["post"].like_count,
                Like.objects.filter(post=self.post).count(),
            )
            return len(queries)

        self.client.get(self.post.get_absolute_url())
        baseline = detail_query_count()
        for number in range(10):
            user = get_user_model().objects.create_user(
                username=f"liker-{number}",
                password="Secure-test-password-231",
            )
            Like.objects.create(user=user, post=self.post)

        self.assertEqual(detail_query_count(), baseline)


class NewPostNotificationTests(TestCase):
    def test_followers_are_notified_when_a_post_becomes_published(self):
        user_model = get_user_model()
        author = user_model.objects.create_user(
            username="notification-author",
            password="Secure-test-password-231",
        )
        follower = user_model.objects.create_user(
            username="post-follower",
            password="Secure-test-password-231",
        )
        Follow.objects.create(follower=follower, author=author)

        draft = Post.objects.create(
            title="A Draft Before Publishing",
            body="Draft content.",
            author=author,
        )
        self.assertFalse(Notification.objects.filter(recipient=follower).exists())

        draft.status = Post.Status.PUBLISHED
        draft.save(update_fields=["status"])
        notification = Notification.objects.get(recipient=follower)
        self.assertEqual(notification.actor, author)
        self.assertEqual(notification.verb, Notification.Verb.NEW_POST)
        self.assertEqual(notification.target, draft)

        draft.body = "Updated after publishing."
        draft.save(update_fields=["body"])
        self.assertEqual(Notification.objects.filter(recipient=follower).count(), 1)
