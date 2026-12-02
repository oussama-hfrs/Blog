from django.contrib.auth import get_user_model
from django.contrib.auth.tokens import default_token_generator
from django.test import TestCase
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from posts.models import Post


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
            "excerpt": "",
            "status": Post.Status.DRAFT,
            "published_at": "",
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
        self.assertRedirects(login, reverse("posts:home"))
        logout = self.client.post(reverse("accounts:logout"))
        self.assertRedirects(logout, reverse("posts:home"))
        self.assertNotIn("_auth_user_id", self.client.session)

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

    def test_anonymous_and_non_staff_users_cannot_use_author_workflow(self):
        response = self.client.get(reverse("accounts:post-create"))
        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={reverse('accounts:post-create')}",
        )

        self.client.force_login(self.reader)
        response = self.client.get(reverse("accounts:post-create"))

        self.assertEqual(response.status_code, 403)

    def test_staff_can_create_and_preview_their_own_draft(self):
        self.client.force_login(self.author)
        response = self.client.post(
            reverse("accounts:post-create"),
            self.post_form_data(),
        )

        created = Post.objects.get(title="A New Draft")
        self.assertEqual(created.author, self.author)
        self.assertRedirects(
            response,
            reverse("accounts:post-preview", args=[created.pk]),
        )
        preview = self.client.get(reverse("accounts:post-preview", args=[created.pk]))
        self.assertContains(preview, "Draft preview")
        self.assertContains(preview, "Draft body")

    def test_author_can_update_and_delete_only_their_own_post(self):
        self.client.force_login(self.author)
        edit = self.client.post(
            reverse("accounts:post-edit", args=[self.post.pk]),
            self.post_form_data(title="Updated Draft"),
        )
        self.assertRedirects(
            edit,
            reverse("accounts:post-preview", args=[self.post.pk]),
        )
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, "Updated Draft")

        self.client.force_login(self.other_author)
        for route_name in ("post-edit", "post-delete", "post-preview"):
            response = self.client.get(
                reverse(f"accounts:{route_name}", args=[self.post.pk])
            )
            self.assertEqual(response.status_code, 404)

        self.client.force_login(self.author)
        deleted = self.client.post(reverse("accounts:post-delete", args=[self.post.pk]))
        self.assertRedirects(deleted, reverse("accounts:dashboard"))
        self.assertFalse(Post.objects.filter(pk=self.post.pk).exists())

    def test_dashboard_contains_only_the_current_authors_posts(self):
        Post.objects.create(
            title="Other author's story",
            body="Body",
            author=self.other_author,
        )
        self.client.force_login(self.author)

        response = self.client.get(reverse("accounts:dashboard"))

        self.assertContains(response, "Author&#x27;s Draft")
        self.assertNotContains(response, "Other author&#x27;s story")
