from unittest.mock import Mock

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.test import RequestFactory, TestCase
from django.urls import reverse

from posts.models import Post

from .models import Comment


class CommentWorkflowTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="writer",
            password="Secure-test-password-231",
        )
        cls.reader = user_model.objects.create_user(
            username="reader",
            password="Secure-test-password-231",
        )
        cls.post = Post.objects.create(
            title="A Published Story",
            body="A post body.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
        )
        cls.draft = Post.objects.create(
            title="A Draft Story",
            body="A private body.",
            author=cls.author,
        )

    def comment_url(self, post=None):
        post = post or self.post
        return reverse("comments:create", kwargs={"post_slug": post.slug})

    def test_only_logged_in_users_can_submit_comments(self):
        response = self.client.post(self.comment_url(), {"body": "Hello"})

        self.assertRedirects(
            response,
            f"{reverse('accounts:login')}?next={self.comment_url()}",
        )
        self.assertEqual(Comment.objects.count(), 0)

    def test_comments_are_created_unapproved_and_only_shown_after_approval(self):
        self.client.force_login(self.reader)
        response = self.client.post(
            self.comment_url(),
            {"body": "A thoughtful response."},
        )

        comment = Comment.objects.get()
        self.assertFalse(comment.approved)
        self.assertRedirects(
            response,
            f"{reverse('posts:detail', args=[self.post.slug])}#comments",
        )
        detail = self.client.get(reverse("posts:detail", args=[self.post.slug]))
        self.assertNotContains(detail, "A thoughtful response.")

        comment.approved = True
        comment.save(update_fields=["approved"])
        detail = self.client.get(reverse("posts:detail", args=[self.post.slug]))
        self.assertContains(detail, "A thoughtful response.")

    def test_honeypot_rejects_submission(self):
        self.client.force_login(self.reader)

        response = self.client.post(
            self.comment_url(),
            {"body": "A bot response.", "website": "filled in"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "form could not be submitted")
        self.assertEqual(Comment.objects.count(), 0)

    def test_rate_limit_blocks_sixth_recent_comment(self):
        Comment.objects.bulk_create(
            [
                Comment(post=self.post, author=self.reader, body=f"Comment {i}")
                for i in range(5)
            ]
        )
        self.client.force_login(self.reader)

        response = self.client.post(
            self.comment_url(),
            {"body": "Too many comments."},
        )

        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "wait a few minutes")
        self.assertEqual(Comment.objects.count(), 5)

    def test_comments_cannot_be_submitted_on_drafts(self):
        self.client.force_login(self.reader)

        response = self.client.post(
            self.comment_url(self.draft),
            {"body": "Comment on a draft"},
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(Comment.objects.count(), 0)

    def test_admin_action_approves_selected_comments(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="Awaiting moderation",
        )
        comment_admin = admin.site._registry[Comment]
        comment_admin.message_user = Mock()

        comment_admin.approve_selected(
            RequestFactory().post("/admin/comments/comment/"),
            Comment.objects.filter(pk=comment.pk),
        )

        comment.refresh_from_db()
        self.assertTrue(comment.approved)
        comment_admin.message_user.assert_called_once()
