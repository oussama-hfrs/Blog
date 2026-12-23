import os
from datetime import timedelta
from io import BytesIO, StringIO

from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.db import connection
from django.test import TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode
from PIL import Image

from accounts.models import Follow, Notification, Profile
from accounts.services import create_notification, weekly_digest_unsubscribe_token
from comments.models import Comment
from posts.models import Bookmark, Category, Like, Post, PostViewDaily, Series


class AccountAndAuthorWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="author",
            password="Secure-test-password-231",
            email="author@example.test",
            is_staff=True,
        )
        cls.other_author = user_model.objects.create_user(
            username="other-author",
            password="Secure-test-password-231",
            is_staff=True,
        )
        cls.reader = user_model.objects.create_user(
            username="reader",
            password="Secure-test-password-231",
        )
        cls.post = Post.objects.create(
            title="Author's Draft",
            body="Draft content",
            author=cls.author,
        )

    def post_form_data(self, **overrides):
        data = {
            "title": "A New Draft",
            "slug": "",
            "body": "Draft body",
            "language": "en",
            "cover_alt": "",
            "excerpt": "",
            "status": Post.Status.DRAFT,
            "published_at": "",
            "series": "",
            "series_order": 1,
            "categories": [],
            "tags": [],
        }
        data.update(overrides)
        return data

    def test_registration_login_and_post_logout(self):
        registration = self.client.post(
            reverse("accounts:register"),
            {
                "username": "new-reader",
                "email": "new-reader@example.test",
                "password1": "A-strong-example-password-998",
                "password2": "A-strong-example-password-998",
            },
        )
        self.assertRedirects(registration, reverse("accounts:login"))
        self.assertTrue(get_user_model().objects.filter(username="new-reader").exists())

        login = self.client.post(
            reverse("accounts:login"),
            {
                "username": "new-reader",
                "password": "A-strong-example-password-998",
            },
        )
        self.assertRedirects(login, reverse("accounts:dashboard"))
        logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout, reverse("posts:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

    @override_settings(
        AXES_FAILURE_LIMIT=5,
        AXES_COOLOFF_TIME=timedelta(minutes=15),
        AXES_USE_ATTEMPT_EXPIRATION=True,
    )
    def test_login_is_locked_after_repeated_failed_attempts(self):
        login_url = reverse("accounts:login")
        credentials = {
            "username": "reader",
            "password": "incorrect-password",
        }

        for _ in range(4):
            response = self.client.post(login_url, credentials)
            self.assertEqual(response.status_code, 200)

        response = self.client.post(login_url, credentials)

        self.assertEqual(response.status_code, 429)

    def test_password_reset_flow_pages_render(self):
        response = self.client.get(reverse("accounts:password-reset"))

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Reset your password")
        self.assertEqual(
            self.client.get(reverse("accounts:password-reset-done")).status_code,
            200,
        )
        self.assertEqual(
            self.client.get(reverse("accounts:password-reset-complete")).status_code,
            200,
        )

    def test_password_reset_email_link_sets_a_new_password(self):
        response = self.client.post(
            reverse("accounts:password-reset"),
            {"email": self.author.email},
        )
        self.assertRedirects(
            response,
            reverse("accounts:password-reset-done"),
        )

        confirm_url = reverse(
            "accounts:password-reset-confirm",
            kwargs={
                "uidb64": urlsafe_base64_encode(force_bytes(self.author.pk)),
                "token": default_token_generator.make_token(self.author),
            },
        )
        redirect = self.client.get(confirm_url)
        self.assertEqual(redirect.status_code, 302)
        confirm_page = self.client.get(redirect["Location"])
        self.assertContains(confirm_page, "Set a new password")

        updated = self.client.post(
            redirect["Location"],
            {
                "new_password1": "A-different-strong-password-449",
                "new_password2": "A-different-strong-password-449",
            },
        )
        self.assertRedirects(
            updated,
            reverse("accounts:password-reset-complete"),
        )
        self.author.refresh_from_db()
        self.assertTrue(self.author.check_password("A-different-strong-password-449"))

    def test_anonymous_users_are_redirected_and_registered_users_can_open_studio(self):
        response = self.client.get(reverse("accounts:post-create"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:post-create')}",
        )

        self.client.force_login(self.reader)
        dashboard = self.client.get(reverse("accounts:dashboard"))
        create = self.client.get(reverse("accounts:post-create"))

        self.assertEqual(dashboard.status_code, 200)
        self.assertContains(dashboard, "My posts")
        self.assertEqual(create.status_code, 200)
        self.assertContains(create, 'name="cover_alt"')

    def test_registered_user_can_create_and_preview_their_own_draft(self):
        self.client.force_login(self.reader)
        response = self.client.post(
            reverse("accounts:post-create"),
            self.post_form_data(cover_alt="A cover for the article."),
        )

        created = Post.objects.get(title="A New Draft")
        self.assertEqual(created.author, self.reader)
        self.assertEqual(created.cover_alt, "A cover for the article.")
        self.assertRedirects(
            response,
            reverse("accounts:post-preview", args=[created.pk]),
        )
        preview = self.client.get(reverse("accounts:post-preview", args=[created.pk]))
        self.assertContains(preview, "Draft preview")
        self.assertContains(preview, "Draft body")

    def test_registered_user_can_publish_and_read_their_article(self):
        self.client.force_login(self.reader)
        response = self.client.post(
            reverse("accounts:post-create"),
            self.post_form_data(status=Post.Status.PUBLISHED),
        )
        post = Post.objects.get(title="A New Draft")
        self.assertEqual(post.author, self.reader)
        self.assertRedirects(
            response,
            reverse("accounts:post-preview", args=[post.pk]),
        )

        self.client.logout()
        public_article = self.client.get(post.get_absolute_url())

        self.assertContains(public_article, "A New Draft")

    def test_registered_user_cannot_manage_another_users_post(self):
        self.client.force_login(self.reader)
        for route_name in ("post-edit", "post-delete", "post-preview"):
            response = self.client.get(
                reverse(f"accounts:{route_name}", args=[self.post.pk])
            )
            self.assertEqual(response.status_code, 404)

    def test_registered_user_can_update_and_delete_only_their_own_post(self):
        post = Post.objects.create(
            title="Reader's Article",
            body="Draft content",
            author=self.reader,
        )
        self.client.force_login(self.reader)
        edit = self.client.post(
            reverse("accounts:post-edit", args=[post.pk]),
            self.post_form_data(title="Updated Draft"),
        )
        self.assertRedirects(
            edit,
            reverse("accounts:post-preview", args=[post.pk]),
        )
        post.refresh_from_db()
        self.assertEqual(post.title, "Updated Draft")

        self.client.force_login(self.other_author)
        for route_name in ("post-edit", "post-delete", "post-preview"):
            response = self.client.get(
                reverse(f"accounts:{route_name}", args=[post.pk])
            )
            self.assertEqual(response.status_code, 404)

        self.client.force_login(self.reader)
        deleted = self.client.post(reverse("accounts:post-delete", args=[post.pk]))
        self.assertRedirects(deleted, reverse("accounts:dashboard"))
        self.assertFalse(Post.objects.filter(pk=post.pk).exists())

    def test_authors_can_create_series_and_only_assign_their_own_series(self):
        self.client.force_login(self.reader)
        create_series = self.client.post(
            reverse("accounts:series-create"),
            {"title": "Learning Django", "description": "A guided series."},
        )
        series = Series.objects.get(title="Learning Django")
        self.assertEqual(series.author, self.reader)
        self.assertEqual(series.slug, "learning-django")
        self.assertRedirects(create_series, reverse("accounts:post-create"))

        other_series = Series.objects.create(
            title="Another author's series",
            author=self.other_author,
        )
        own_post = self.client.post(
            reverse("accounts:post-create"),
            self.post_form_data(
                title="First Series Part",
                series=series.pk,
                series_order=1,
            ),
        )
        post = Post.objects.get(title="First Series Part")
        self.assertRedirects(
            own_post,
            reverse("accounts:post-preview", args=[post.pk]),
        )
        self.assertEqual(post.series, series)

        rejected = self.client.post(
            reverse("accounts:post-create"),
            self.post_form_data(
                title="Unauthorized Series Part",
                series=other_series.pk,
            ),
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertIn("series", rejected.context["form"].errors)
        self.assertFalse(Post.objects.filter(title="Unauthorized Series Part").exists())

    def test_dashboard_contains_only_the_current_authors_posts(self):
        Post.objects.create(
            title="Other author's article",
            body="Body",
            author=self.other_author,
        )
        self.client.force_login(self.author)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertContains(response, "Author&#x27;s Draft")
        self.assertNotContains(response, "Other author&#x27;s article")


class InstantSubmissionTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="submitter",
            password="Secure-test-password-231",
        )
        cls.other_author = user_model.objects.create_user(
            username="different-author",
            password="Secure-test-password-231",
        )
        cls.category = Category.objects.create(name="Community")
        cls.own_series = Series.objects.create(
            title="Writing Together",
            author=cls.author,
        )
        cls.other_series = Series.objects.create(
            title="Private to another author",
            author=cls.other_author,
        )

    def submission_data(self, **overrides):
        data = {
            "title": "A Community Post",
            "category": self.category.pk,
            "tags": "community, writing",
            "excerpt": "",
            "body": "A useful community post with enough detail. " * 4,
            "language": "en",
            "cover_alt": "",
            "website": "",
            "action": "publish",
        }
        data.update(overrides)
        return data

    @staticmethod
    def image_upload(image_format, filename=None, size=(2, 2)):
        file_buffer = BytesIO()
        Image.new("RGB", size, color="red").save(file_buffer, format=image_format)
        return SimpleUploadedFile(
            filename or f"cover.{image_format.lower()}",
            file_buffer.getvalue(),
            content_type=f"image/{image_format.lower()}",
        )

    def test_submit_requires_login_and_returns_to_submit_after_login(self):
        response = self.client.get(reverse("submit_post"))

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('submit_post')}",
        )

    def test_submit_is_article_only_and_posted_type_values_are_ignored(self):
        self.client.force_login(self.author)
        form = self.client.get(reverse("submit_post"))
        self.assertContains(form, 'name="category"')
        self.assertContains(form, 'name="cover_alt"')
        self.assertNotContains(form, 'name="post_' + 'type"')
        self.assertNotContains(form, 'name="type"')

        article_response = self.client.post(
            reverse("submit_post"),
            self.submission_data(
                author=self.other_author.pk,
                cover_alt="A descriptive cover",
                **{"post_" + "type": "st" + "ory", "type": "st" + "ory"},
            ),
        )
        article = Post.objects.get(title="A Community Post")

        self.assertRedirects(article_response, article.get_absolute_url())
        self.assertEqual(article.author, self.author)
        self.assertEqual(article.cover_alt, "A descriptive cover")
        self.assertEqual(article.status, Post.Status.PUBLISHED)
        self.assertLessEqual(article.published_at, timezone.now())
        self.assertEqual(article.excerpt, self.submission_data()["body"].strip())
        self.assertEqual(list(article.categories.all()), [self.category])
        self.assertEqual(
            set(article.tags.values_list("name", flat=True)),
            {"community", "writing"},
        )

        self.client.logout()
        home = self.client.get(reverse("posts:home"))
        filtered = self.client.get(
            reverse("posts:home"),
            {"type": "st" + "ory"},
        )
        self.assertContains(home, "A Community Post")
        self.assertContains(filtered, "A Community Post")
        self.assertNotContains(home, "St" + "ory")
        self.assertEqual(
            self.client.get("/stories/").status_code,
            301,
        )

    def test_drafts_are_private_and_action_cannot_set_removed_status(self):
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("submit_post"),
            self.submission_data(action="draft", status=Post.Status.REMOVED),
        )
        draft = Post.objects.get(title="A Community Post")

        self.assertRedirects(
            response,
            reverse("accounts:post-preview", args=[draft.pk]),
        )
        self.assertEqual(draft.status, Post.Status.DRAFT)
        self.client.logout()
        self.assertNotContains(self.client.get("/"), "A Community Post")
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)

    def test_submission_only_accepts_a_series_owned_by_the_author(self):
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("submit_post"),
            self.submission_data(
                title="Series Submission",
                series=self.own_series.pk,
                series_order=2,
            ),
        )
        post = Post.objects.get(title="Series Submission")
        self.assertRedirects(response, post.get_absolute_url())
        self.assertEqual(post.series, self.own_series)
        self.assertEqual(post.series_order, 2)

        rejected = self.client.post(
            reverse("submit_post"),
            self.submission_data(
                title="Foreign Series Submission",
                series=self.other_series.pk,
            ),
        )
        self.assertEqual(rejected.status_code, 200)
        self.assertIn("series", rejected.context["form"].errors)
        self.assertFalse(
            Post.objects.filter(title="Foreign Series Submission").exists()
        )

    def test_validation_rejects_short_title_body_and_more_than_five_tags(self):
        self.client.force_login(self.author)
        invalid_submissions = (
            ({"title": "Four"}, "title"),
            ({"title": "T" * 151}, "title"),
            ({"body": "Too short"}, "body"),
            ({"tags": "one, two, three, four, five, six"}, "tags"),
            (
                {
                    "body": "A valid opening paragraph. "
                    + "\n".join(
                        f"[link {number}](https://example.test/{number})"
                        for number in range(11)
                    )
                },
                "body",
            ),
        )
        for overrides, field in invalid_submissions:
            with self.subTest(field=field):
                response = self.client.post(
                    reverse("submit_post"),
                    self.submission_data(**overrides),
                )
                self.assertEqual(response.status_code, 200)
                self.assertIn(field, response.context["form"].errors)
        self.assertEqual(Post.objects.count(), 0)

    def test_honeypot_rejects_submission(self):
        self.client.force_login(self.author)

        response = self.client.post(
            reverse("submit_post"),
            self.submission_data(website="filled by a bot"),
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("website", response.context["form"].errors)
        self.assertEqual(Post.objects.count(), 0)

    @override_settings(REQUIRE_VERIFIED_EMAIL_TO_PUBLISH=True)
    def test_verified_email_setting_blocks_unverified_publishing(self):
        self.client.force_login(self.author)

        response = self.client.post(
            reverse("submit_post"),
            self.submission_data(),
        )

        self.assertContains(response, "Verify your email address")
        self.assertEqual(Post.objects.count(), 0)

    def test_legacy_form_cannot_set_removed_status(self):
        self.client.force_login(self.author)

        response = self.client.post(
            reverse("accounts:post-create"),
            {
                "title": "A Removed Post",
                "slug": "",
                "body": "Body",
                "excerpt": "",
                "status": Post.Status.REMOVED,
                "published_at": "",
                "categories": [],
                "tags": [],
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn("status", response.context["form"].errors)
        self.assertFalse(Post.objects.filter(title="A Removed Post").exists())

    def test_cover_image_checks_real_format_and_size_and_uses_random_name(self):
        self.client.force_login(self.author)
        gif_named_png = self.image_upload("GIF", filename="cover.png")
        invalid_format = self.client.post(
            reverse("submit_post"),
            self.submission_data(cover_image=gif_named_png),
        )
        self.assertEqual(invalid_format.status_code, 200)
        self.assertIn("cover_image", invalid_format.context["form"].errors)

        large_buffer = BytesIO()
        large_image = Image.frombytes("RGB", (900, 900), os.urandom(900 * 900 * 3))
        large_image.save(large_buffer, format="PNG")
        oversized = SimpleUploadedFile(
            "cover.png",
            large_buffer.getvalue(),
            content_type="image/png",
        )
        too_large = self.client.post(
            reverse("submit_post"),
            self.submission_data(cover_image=oversized),
        )
        self.assertEqual(too_large.status_code, 200)
        self.assertIn("cover_image", too_large.context["form"].errors)

        valid_image = self.image_upload("PNG", filename="user-controlled.png")
        published = self.client.post(
            reverse("submit_post"),
            self.submission_data(cover_image=valid_image),
        )
        post = Post.objects.get(title="A Community Post")
        self.assertRedirects(published, post.get_absolute_url())
        self.assertRegex(post.cover_image.name, r"^covers/[0-9a-f]{32}\.png$")

    def test_new_and_existing_account_rate_limits(self):
        self.client.force_login(self.author)
        for number in range(2):
            Post.objects.create(
                title=f"New account post {number}",
                body="body",
                author=self.author,
            )
        limited_new = self.client.post(
            reverse("submit_post"),
            self.submission_data(title="Third new account post"),
        )
        self.assertContains(limited_new, "2 posts per 24 hours")

        old_author = get_user_model().objects.create_user(
            username="established",
            password="Secure-test-password-231",
            date_joined=timezone.now() - timedelta(days=2),
        )
        for number in range(5):
            Post.objects.create(
                title=f"Hourly post {number}",
                body="body",
                author=old_author,
            )
        self.client.force_login(old_author)
        limited_hourly = self.client.post(
            reverse("submit_post"),
            self.submission_data(title="Sixth hourly post"),
        )
        self.assertContains(limited_hourly, "5 posts per hour")

        daily_author = get_user_model().objects.create_user(
            username="daily-writer",
            password="Secure-test-password-231",
            date_joined=timezone.now() - timedelta(days=2),
        )
        for number in range(20):
            Post.objects.create(
                title=f"Daily post {number}",
                body="body",
                author=daily_author,
            )
        Post.objects.filter(author=daily_author).update(
            created_at=timezone.now() - timedelta(hours=2),
        )
        self.client.force_login(daily_author)
        limited_daily = self.client.post(
            reverse("submit_post"),
            self.submission_data(title="Twenty-first daily post"),
        )
        self.assertContains(limited_daily, "20 posts per day")

    def test_legacy_post_edit_cannot_unpublish_an_existing_published_post(self):
        post = Post.objects.create(
            title="Published before edit",
            body="Existing body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        published_at = post.published_at
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("accounts:post-edit", args=[post.pk]),
            {
                "title": post.title,
                "slug": post.slug,
                "body": post.body,
                "language": post.language,
                "excerpt": "",
                "status": Post.Status.DRAFT,
                "published_at": "",
                "categories": [],
                "tags": [],
            },
        )

        self.assertRedirects(
            response,
            reverse("accounts:post-preview", args=[post.pk]),
        )
        post.refresh_from_db()
        self.assertEqual(post.status, Post.Status.PUBLISHED)
        self.assertEqual(post.published_at, published_at)


class UserProfileTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="profile-author",
            password="Secure-test-password-231",
            email="profile-author@example.test",
        )
        cls.other_user = user_model.objects.create_user(
            username="another-profile",
            password="Secure-test-password-231",
        )

    def test_public_profile_shows_only_published_posts_and_profile_details(self):
        profile = self.author.profile
        profile.bio = "I write about community."
        profile.website = "https://author.example.test"
        profile.social_links = ["https://social.example.test/author"]
        profile.save()
        Post.objects.create(
            title="Public profile post",
            body="Published body",
            author=self.author,
            status=Post.Status.PUBLISHED,
        )
        Post.objects.create(
            title="Private profile draft",
            body="Draft body",
            author=self.author,
        )

        response = self.client.get(
            reverse("public_profile", args=[self.author.username])
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "I write about community.")
        self.assertContains(response, "1 published post")
        self.assertContains(response, "Public profile post")
        self.assertNotContains(response, "Private profile draft")
        self.assertNotContains(response, self.author.email)
        self.assertEqual(
            self.client.get(
                reverse("public_profile", args=["missing-user"])
            ).status_code,
            404,
        )

    def test_profile_settings_are_private_and_extra_fields_are_ignored(self):
        settings_url = reverse("profile_settings")
        anonymous_response = self.client.get(settings_url)
        self.assertRedirects(
            anonymous_response,
            f"{reverse('accounts:login')}?next={settings_url}",
        )

        self.client.force_login(self.author)
        response = self.client.post(
            settings_url,
            {
                "bio": "A short biography.",
                "website": "https://author.example.test",
                "social_links": "https://social.example.test/author",
                "email_notifications": "on",
                "weekly_digest": "on",
                "banned_from_publishing": "on",
                "email_verified": "on",
                "user": self.other_user.pk,
            },
        )

        self.assertRedirects(response, settings_url)
        self.author.profile.refresh_from_db()
        self.other_user.profile.refresh_from_db()
        self.assertEqual(self.author.profile.bio, "A short biography.")
        self.assertEqual(
            self.author.profile.social_links,
            ["https://social.example.test/author"],
        )
        self.assertTrue(self.author.profile.email_notifications)
        self.assertTrue(self.author.profile.weekly_digest)
        self.assertFalse(self.author.profile.banned_from_publishing)
        self.assertFalse(self.author.profile.email_verified)
        self.assertEqual(self.author.profile.user, self.author)
        self.assertEqual(self.other_user.profile.bio, "")
        self.assertFalse(self.other_user.profile.weekly_digest)

    def test_profile_form_validates_urls_bio_and_real_avatar_type(self):
        self.client.force_login(self.author)
        invalid_gif_buffer = BytesIO()
        Image.new("RGB", (2, 2), color="blue").save(invalid_gif_buffer, format="GIF")
        invalid_gif = SimpleUploadedFile(
            "avatar.png",
            invalid_gif_buffer.getvalue(),
            content_type="image/png",
        )
        invalid = self.client.post(
            reverse("profile_settings"),
            {
                "bio": "x" * 301,
                "website": "javascript:alert(1)",
                "social_links": "not-a-url",
                "avatar": invalid_gif,
            },
        )

        self.assertEqual(invalid.status_code, 200)
        self.assertIn("bio", invalid.context["form"].errors)
        self.assertIn("website", invalid.context["form"].errors)
        self.assertIn("social_links", invalid.context["form"].errors)
        self.assertIn("avatar", invalid.context["form"].errors)

    def test_profile_avatar_uses_randomized_filename(self):
        self.client.force_login(self.author)
        buffer = BytesIO()
        Image.new("RGB", (2, 2), color="green").save(buffer, format="PNG")

        response = self.client.post(
            reverse("profile_settings"),
            {
                "bio": "",
                "website": "",
                "social_links": "",
                "avatar": SimpleUploadedFile(
                    "user-controlled-name.png",
                    buffer.getvalue(),
                    content_type="image/png",
                ),
            },
        )

        self.assertRedirects(response, reverse("profile_settings"))
        self.author.profile.refresh_from_db()
        self.assertRegex(
            self.author.profile.avatar.name,
            r"^avatars/[0-9a-f]{32}\.png$",
        )


class FollowAndNotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="followed-author",
            password="Secure-test-password-231",
            email="author@example.test",
        )
        cls.follower = user_model.objects.create_user(
            username="follower",
            password="Secure-test-password-231",
            email="follower@example.test",
        )
        cls.other_user = user_model.objects.create_user(
            username="notification-reader",
            password="Secure-test-password-231",
        )
        cls.post = Post.objects.create(
            title="A Followed Post",
            body="Published text.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
        )

    def test_follow_toggle_updates_profile_and_private_following_feed(self):
        url = reverse("follow-toggle", args=[self.author.username])
        self.assertRedirects(
            self.client.post(url),
            f"{reverse('accounts:login')}?next={url}",
        )

        self.client.force_login(self.follower)
        followed = self.client.post(url)
        self.assertRedirects(
            followed, reverse("public_profile", args=[self.author.username])
        )
        self.assertTrue(
            Follow.objects.filter(follower=self.follower, author=self.author).exists()
        )
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.author,
                verb=Notification.Verb.NEW_FOLLOWER,
            ).count(),
            1,
        )
        profile = self.client.get(
            reverse("public_profile", args=[self.author.username])
        )
        self.assertContains(profile, "1 follower")

        Post.objects.create(
            title="A Private Followed Draft",
            body="Draft text.",
            author=self.author,
        )
        feed = self.client.get(reverse("following"))
        self.assertContains(feed, "A Followed Post")
        self.assertNotContains(feed, "A Private Followed Draft")

        unfollowed = self.client.post(url)
        self.assertRedirects(
            unfollowed, reverse("public_profile", args=[self.author.username])
        )
        self.assertFalse(
            Follow.objects.filter(follower=self.follower, author=self.author).exists()
        )
        self.assertNotContains(self.client.get(reverse("following")), "A Followed Post")

    def test_self_follow_is_rejected_without_self_notification(self):
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("follow-toggle", args=[self.author.username])
        )

        self.assertRedirects(
            response,
            reverse("public_profile", args=[self.author.username]),
        )
        self.assertFalse(Follow.objects.filter(follower=self.author).exists())
        self.assertFalse(
            Notification.objects.filter(
                recipient=self.author,
                actor=self.author,
            ).exists()
        )

    def test_notifications_are_private_and_can_be_marked_read(self):
        notification = create_notification(
            recipient=self.follower,
            actor=self.author,
            verb=Notification.Verb.LIKE_ON_POST,
            target=self.post,
        )
        private_notification = create_notification(
            recipient=self.other_user,
            actor=self.author,
            verb=Notification.Verb.LIKE_ON_POST,
            target=self.post,
        )
        self.client.force_login(self.follower)

        page = self.client.get(reverse("notifications"))
        self.assertContains(page, "1 unread notification")
        self.assertContains(page, "like on your post")
        self.assertEqual(page.context["unread_notification_count"], 1)

        marked = self.client.post(reverse("notification-read", args=[notification.pk]))
        self.assertRedirects(marked, reverse("notifications"))
        notification.refresh_from_db()
        self.assertTrue(notification.read)
        self.assertEqual(
            self.client.post(
                reverse("notification-read", args=[private_notification.pk])
            ).status_code,
            404,
        )

        unread = create_notification(
            recipient=self.follower,
            actor=self.author,
            verb=Notification.Verb.NEW_POST,
            target=self.post,
        )
        marked_all = self.client.post(reverse("notifications-read-all"))
        self.assertRedirects(marked_all, reverse("notifications"))
        unread.refresh_from_db()
        self.assertTrue(unread.read)
        self.assertContains(self.client.get(reverse("notifications")), "0 unread")

    def test_notification_query_count_stays_constant_as_rows_grow(self):
        create_notification(
            recipient=self.follower,
            actor=self.author,
            verb=Notification.Verb.NEW_POST,
            target=self.post,
        )
        self.client.force_login(self.follower)

        def notification_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse("notifications"))
            self.assertEqual(response.status_code, 200)
            return len(queries)

        baseline = notification_query_count()
        for _ in range(10):
            create_notification(
                recipient=self.follower,
                actor=self.author,
                verb=Notification.Verb.NEW_POST,
                target=self.post,
            )
        self.assertEqual(notification_query_count(), baseline)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_email_notifications_require_user_preference_and_skip_self(self):
        self.author.profile.email_notifications = True
        self.author.profile.save(update_fields=["email_notifications"])

        create_notification(
            recipient=self.author,
            actor=self.follower,
            verb=Notification.Verb.NEW_FOLLOWER,
            target=self.follower,
        )
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.author.email])

        create_notification(
            recipient=self.author,
            actor=self.author,
            verb=Notification.Verb.NEW_FOLLOWER,
            target=self.author,
        )
        self.assertEqual(len(mail.outbox), 1)


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class WeeklyDigestTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            username="digest-author",
            password="Secure-test-password-231",
        )
        self.empty_author = user_model.objects.create_user(
            username="digest-author-without-posts",
            password="Secure-test-password-231",
        )
        self.reader = user_model.objects.create_user(
            username="digest-reader",
            password="Secure-test-password-231",
            email="digest-reader@example.test",
        )
        self.empty_reader = user_model.objects.create_user(
            username="empty-digest-reader",
            password="Secure-test-password-231",
            email="empty-reader@example.test",
        )
        self.opted_out_reader = user_model.objects.create_user(
            username="opted-out-reader",
            password="Secure-test-password-231",
            email="opted-out@example.test",
        )
        Profile.objects.filter(user=self.reader).update(weekly_digest=True)
        Profile.objects.filter(user=self.empty_reader).update(weekly_digest=True)
        Follow.objects.create(follower=self.reader, author=self.author)
        Follow.objects.create(follower=self.empty_reader, author=self.empty_author)
        Follow.objects.create(follower=self.opted_out_reader, author=self.author)
        now = timezone.now()
        Post.objects.create(
            title="A recent followed article",
            body="A new post for the digest.",
            excerpt="Digest excerpt.",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=2),
        )
        Post.objects.create(
            title="An old followed article",
            body="Too old for the digest.",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now - timedelta(days=8),
        )
        Post.objects.create(
            title="A future followed article",
            body="Not published yet.",
            author=self.author,
            status=Post.Status.PUBLISHED,
            published_at=now + timedelta(days=1),
        )

    @override_settings(SITE_URL="https://fieldnotes.example.test")
    def test_command_emails_recent_followed_posts_with_text_html_and_unsubscribe(self):
        Profile.objects.filter(user=self.reader).update(email_notifications=False)
        output = StringIO()

        call_command("send_weekly_digest", stdout=output)

        self.assertEqual(len(mail.outbox), 1)
        message = mail.outbox[0]
        self.assertEqual(message.to, [self.reader.email])
        self.assertIn("A recent followed article", message.body)
        self.assertNotIn("An old followed article", message.body)
        self.assertNotIn("A future followed article", message.body)
        self.assertEqual(len(message.alternatives), 1)
        html_body, content_type = message.alternatives[0]
        self.assertEqual(content_type, "text/html")
        self.assertIn("Digest excerpt.", html_body)
        unsubscribe_url = "https://fieldnotes.example.test" + reverse(
            "accounts:digest-unsubscribe",
            kwargs={
                "token": weekly_digest_unsubscribe_token(self.reader),
            },
        )
        self.assertIn(unsubscribe_url, message.body)
        self.assertIn(unsubscribe_url, html_body)
        self.assertIn("1 email(s) sent", output.getvalue())

    def test_dry_run_reports_only_eligible_opted_in_recipients(self):
        output = StringIO()

        call_command("send_weekly_digest", "--dry-run", stdout=output)

        self.assertIn(self.reader.email, output.getvalue())
        self.assertNotIn(self.empty_reader.email, output.getvalue())
        self.assertNotIn(self.opted_out_reader.email, output.getvalue())
        self.assertIn("1 eligible recipient(s)", output.getvalue())
        self.assertEqual(mail.outbox, [])

    def test_signed_unsubscribe_works_anonymously_without_changing_other_email(self):
        token = weekly_digest_unsubscribe_token(self.reader)
        url = reverse("accounts:digest-unsubscribe", kwargs={"token": token})

        confirmation = self.client.get(url)

        self.assertEqual(confirmation.status_code, 200)
        self.assertContains(confirmation, "Confirm to stop receiving")
        self.reader.profile.refresh_from_db()
        self.assertTrue(self.reader.profile.weekly_digest)

        response = self.client.post(url)

        self.assertContains(response, "Digest emails turned off")
        self.reader.profile.refresh_from_db()
        self.assertFalse(self.reader.profile.weekly_digest)
        self.assertFalse(self.reader.profile.email_notifications)

    def test_invalid_unsubscribe_signature_is_not_accepted(self):
        response = self.client.get(
            reverse("accounts:digest-unsubscribe", kwargs={"token": "invalid"})
        )

        self.assertEqual(response.status_code, 404)


class AuthorStatsDashboardTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.author = user_model.objects.create_user(
            username="stats-author",
            password="Secure-test-password-231",
        )
        self.reader = user_model.objects.create_user(
            username="stats-reader",
            password="Secure-test-password-231",
        )
        self.other_author = user_model.objects.create_user(
            username="other-stats-author",
            password="Secure-test-password-231",
        )
        self.low_post = Post.objects.create(
            title="Lower views article",
            body="Post body",
            author=self.author,
            view_count=4,
        )
        self.high_post = Post.objects.create(
            title="Higher views article",
            body="Post body",
            author=self.author,
            view_count=8,
        )
        self.other_post = Post.objects.create(
            title="Another author's private stats",
            body="Post body",
            author=self.other_author,
            view_count=100,
        )
        self.client.force_login(self.author)

    def test_dashboard_totals_are_private_and_posts_sort_by_metrics(self):
        Like.objects.create(user=self.reader, post=self.low_post)
        Like.objects.create(user=self.other_author, post=self.low_post)
        Like.objects.create(user=self.reader, post=self.high_post)
        Like.objects.create(user=self.author, post=self.other_post)
        Bookmark.objects.create(user=self.reader, post=self.low_post)
        Bookmark.objects.create(user=self.reader, post=self.high_post)
        Bookmark.objects.create(user=self.other_author, post=self.high_post)
        Bookmark.objects.create(user=self.reader, post=self.other_post)
        Comment.objects.create(
            post=self.low_post,
            author=self.reader,
            body="Approved comment",
            approved=True,
        )
        Comment.objects.create(
            post=self.high_post,
            author=self.reader,
            body="Another approved comment",
            approved=True,
        )
        Comment.objects.create(
            post=self.high_post,
            author=self.reader,
            body="Hidden comment",
            approved=True,
            hidden=True,
        )
        Comment.objects.create(
            post=self.high_post,
            author=self.reader,
            body="Pending comment",
            approved=False,
        )
        Comment.objects.create(
            post=self.other_post,
            author=self.reader,
            body="Other author's comment",
            approved=True,
        )

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertEqual(
            response.context["author_totals"],
            {"views": 12, "likes": 3, "bookmarks": 3, "comments": 2},
        )
        self.assertNotContains(response, self.other_post.title)
        self.assertEqual(
            list(
                self.client.get(
                    reverse("accounts:dashboard"),
                    {"sort": "-views"},
                ).context["posts"]
            ),
            [self.high_post, self.low_post],
        )
        self.assertEqual(
            list(
                self.client.get(
                    reverse("accounts:dashboard"),
                    {"sort": "-likes"},
                ).context["posts"]
            ),
            [self.low_post, self.high_post],
        )

    def test_views_chart_covers_only_the_authors_last_30_days(self):
        today = timezone.localdate()
        PostViewDaily.objects.create(
            post=self.low_post,
            date=today - timedelta(days=2),
            count=3,
        )
        PostViewDaily.objects.create(
            post=self.high_post,
            date=today - timedelta(days=2),
            count=2,
        )
        PostViewDaily.objects.create(
            post=self.low_post,
            date=today - timedelta(days=31),
            count=50,
        )
        PostViewDaily.objects.create(
            post=self.other_post,
            date=today - timedelta(days=2),
            count=100,
        )

        response = self.client.get(reverse("accounts:dashboard"))
        chart = response.context["daily_views"]
        counts_by_date = {point["date"]: point["count"] for point in chart}

        self.assertEqual(len(chart), 30)
        self.assertEqual(chart[0]["date"], today - timedelta(days=29))
        self.assertEqual(chart[-1]["date"], today)
        self.assertEqual(counts_by_date[today - timedelta(days=2)], 5)
        self.assertNotIn(today - timedelta(days=31), counts_by_date)

    def test_dashboard_query_count_does_not_grow_with_post_count(self):
        def dashboard_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(reverse("accounts:dashboard"))
            self.assertEqual(response.status_code, 200)
            return len(queries)

        baseline = dashboard_query_count()
        for number in range(10):
            Post.objects.create(
                title=f"Additional stats post {number}",
                body="Post body",
                author=self.author,
            )

        self.assertEqual(dashboard_query_count(), baseline)
