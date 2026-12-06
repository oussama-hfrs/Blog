from datetime import timedelta
from unittest.mock import Mock

from django.contrib import admin
from django.contrib.auth import get_user_model
from django.db import connection
from django.test import RequestFactory, TestCase, override_settings
from django.test.utils import CaptureQueriesContext
from django.urls import reverse
from django.utils import timezone

from accounts.models import Notification, Profile
from posts.models import Post

from .models import Comment, Report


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

    def test_replies_are_threaded_one_level_and_remain_moderated(self):
        parent = Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Top-level comment",
            approved=True,
        )
        reply = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="First-level reply",
            approved=True,
            parent=parent,
        )
        self.client.force_login(self.author)
        url = self.comment_url()
        form_page = self.client.get(f"{url}?parent={reply.pk}")
        self.assertEqual(form_page.context["form"].initial["parent"], reply)

        response = self.client.post(
            url,
            {
                "body": "Reply to a reply",
                "parent": reply.pk,
                "website": "",
            },
        )
        nested_reply = Comment.objects.get(body="Reply to a reply")

        self.assertEqual(nested_reply.parent, parent)
        self.assertFalse(nested_reply.approved)
        self.assertRedirects(
            response,
            f"{reverse('posts:detail', args=[self.post.slug])}#comments",
        )
        detail = self.client.get(self.post.get_absolute_url())
        self.assertContains(detail, "Top-level comment")
        self.assertContains(detail, "First-level reply")
        self.assertNotContains(detail, "Reply to a reply")

    def test_users_can_edit_only_their_own_recent_comments(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="Original comment",
            approved=True,
        )
        self.client.force_login(self.reader)
        edit_url = reverse("comments:edit", args=[comment.pk])
        self.assertEqual(self.client.get(edit_url).status_code, 200)
        updated = self.client.post(edit_url, {"body": "Updated comment"})
        self.assertRedirects(
            updated,
            f"{reverse('posts:detail', args=[self.post.slug])}#comments",
        )
        comment.refresh_from_db()
        self.assertEqual(comment.body, "Updated comment")

        self.client.force_login(self.author)
        self.assertEqual(
            self.client.post(reverse("comments:delete", args=[comment.pk])).status_code,
            404,
        )
        self.assertEqual(self.client.get(edit_url).status_code, 404)
        self.client.force_login(self.reader)
        Comment.objects.filter(pk=comment.pk).update(
            created_at=timezone.now() - timedelta(minutes=16)
        )
        self.assertEqual(self.client.get(edit_url).status_code, 404)

    def test_comment_deletion_confirms_then_soft_deletes_only_when_replied_to(self):
        parent = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="Parent to remove",
            approved=True,
        )
        reply = Comment.objects.create(
            post=self.post,
            author=self.author,
            body="A visible reply",
            approved=True,
            parent=parent,
        )
        self.client.force_login(self.reader)
        delete_url = reverse("comments:delete", args=[parent.pk])
        confirmation = self.client.get(delete_url)
        self.assertContains(confirmation, "Delete your response?")
        self.assertTrue(Comment.objects.filter(pk=parent.pk).exists())
        deleted = self.client.post(delete_url)

        self.assertRedirects(
            deleted,
            f"{reverse('posts:detail', args=[self.post.slug])}#comments",
        )
        parent.refresh_from_db()
        self.assertTrue(parent.is_deleted)
        self.assertEqual(parent.body, "")
        self.assertTrue(Comment.objects.filter(pk=reply.pk).exists())
        self.assertContains(self.client.get(self.post.get_absolute_url()), "[deleted]")

        standalone = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="No replies",
            approved=True,
        )
        self.client.post(reverse("comments:delete", args=[standalone.pk]))
        self.assertFalse(Comment.objects.filter(pk=standalone.pk).exists())

    def test_anonymous_users_are_redirected_from_comment_write_routes(self):
        comment = Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="Owned comment",
        )
        for route_name in ("edit", "delete"):
            url = reverse(f"comments:{route_name}", args=[comment.pk])
            self.assertRedirects(
                self.client.get(url),
                f"{reverse('accounts:login')}?next={url}",
            )

    def test_post_detail_comment_queries_stay_constant_as_threads_grow(self):
        def detail_query_count():
            with CaptureQueriesContext(connection) as queries:
                response = self.client.get(self.post.get_absolute_url())
            self.assertEqual(response.status_code, 200)
            return len(queries)

        root = Comment.objects.create(
            post=self.post,
            author=self.author,
            body="Initial root",
            approved=True,
        )
        Comment.objects.create(
            post=self.post,
            author=self.reader,
            body="Initial reply",
            approved=True,
            parent=root,
        )
        self.client.get(self.post.get_absolute_url())
        baseline = detail_query_count()
        for number in range(10):
            root = Comment.objects.create(
                post=self.post,
                author=self.author,
                body=f"Root {number}",
                approved=True,
            )
            Comment.objects.create(
                post=self.post,
                author=self.reader,
                body=f"Reply {number}",
                approved=True,
                parent=root,
            )

        self.assertEqual(detail_query_count(), baseline)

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
        self.assertEqual(
            Notification.objects.filter(
                recipient=self.author,
                verb=Notification.Verb.COMMENT_ON_POST,
            ).count(),
            1,
        )


class ReportAndModerationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        user_model = get_user_model()
        cls.author = user_model.objects.create_user(
            username="reported-author",
            password="Secure-test-password-231",
        )
        cls.readers = [
            user_model.objects.create_user(
                username=f"reporter-{number}",
                password="Secure-test-password-231",
            )
            for number in range(3)
        ]
        cls.staff = user_model.objects.create_user(
            username="moderator",
            password="Secure-test-password-231",
            is_staff=True,
        )
        cls.post = Post.objects.create(
            title="A Reportable Post",
            body="A public post for reports.",
            author=cls.author,
            status=Post.Status.PUBLISHED,
        )

    def test_new_users_receive_a_profile_automatically(self):
        user = get_user_model().objects.create_user(
            username="profiled-user",
            password="Secure-test-password-231",
        )

        profile = Profile.objects.get(user=user)

        self.assertFalse(profile.banned_from_publishing)
        self.assertFalse(profile.email_verified)

    def report_post(self, user, post=None):
        self.client.force_login(user)
        return self.client.post(
            reverse("report_post", args=[(post or self.post).pk]),
            {"reason": Report.Reason.SPAM, "note": "Please review this."},
        )

    def test_report_requires_login_and_duplicate_reports_are_blocked(self):
        url = reverse("report_post", args=[self.post.pk])
        anonymous = self.client.get(url)
        self.assertRedirects(
            anonymous,
            f"{reverse('accounts:login')}?next={url}",
        )

        first = self.report_post(self.readers[0])
        duplicate = self.client.post(
            url,
            {"reason": Report.Reason.SPAM, "note": "Another report."},
        )

        self.assertRedirects(first, f"{self.post.get_absolute_url()}#comments")
        self.assertEqual(duplicate.status_code, 200)
        self.assertContains(duplicate, "already reported this item")
        self.assertEqual(Report.objects.count(), 1)

    def test_three_distinct_reports_auto_hide_post_and_comment(self):
        for index, reader in enumerate(self.readers):
            response = self.report_post(reader)
            expected_url = (
                reverse("posts:home")
                if index == 2
                else f"{self.post.get_absolute_url()}#comments"
            )
            self.assertRedirects(response, expected_url)

        self.post.refresh_from_db()
        self.assertEqual(Report.objects.count(), 3)
        self.assertEqual(self.post.status, Post.Status.REMOVED)
        self.assertTrue(self.post.removed_reason)
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.author,
                verb=Notification.Verb.POST_REMOVED,
            ).exists()
        )
        self.assertEqual(self.client.get(self.post.get_absolute_url()).status_code, 404)

        comment = Comment.objects.create(
            post=Post.objects.create(
                title="Comment report target",
                body="A separate published post.",
                author=self.author,
                status=Post.Status.PUBLISHED,
            ),
            author=self.author,
            body="A comment to hide.",
            approved=True,
        )
        for reader in self.readers:
            self.client.force_login(reader)
            self.client.post(
                reverse("report_comment", args=[comment.pk]),
                {"reason": Report.Reason.ABUSE, "note": ""},
            )

        comment.refresh_from_db()
        self.assertTrue(comment.hidden)
        self.assertTrue(comment.removed_reason)
        detail = self.client.get(comment.post.get_absolute_url())
        self.assertNotContains(detail, "A comment to hide.")

    @override_settings(REPORT_AUTO_HIDE_THRESHOLD=2)
    def test_report_threshold_setting_controls_auto_hide(self):
        self.report_post(self.readers[0])
        self.assertEqual(
            Post.objects.get(pk=self.post.pk).status, Post.Status.PUBLISHED
        )
        self.report_post(self.readers[1])
        self.assertEqual(Post.objects.get(pk=self.post.pk).status, Post.Status.REMOVED)

    def test_staff_can_restore_hidden_post_and_non_staff_cannot_open_queue(self):
        for reader in self.readers:
            self.report_post(reader)

        self.client.force_login(self.readers[0])
        self.assertEqual(self.client.get(reverse("moderation_queue")).status_code, 403)
        self.client.force_login(self.staff)
        queue = self.client.get(reverse("moderation_queue"))
        self.assertContains(queue, self.post.title)
        report = Report.objects.filter(
            content_type__model="post",
            object_id=self.post.pk,
        ).first()
        response = self.client.post(
            reverse("moderation_action", args=[report.pk]),
            {"action": "restore"},
        )

        self.assertRedirects(response, reverse("moderation_queue"))
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, Post.Status.PUBLISHED)
        self.assertEqual(self.post.removed_reason, "")
        self.assertFalse(Report.objects.filter(status=Report.Status.OPEN).exists())
        self.assertTrue(
            Notification.objects.filter(
                recipient=self.author,
                verb=Notification.Verb.POST_RESTORED,
            ).exists()
        )

    def test_report_admin_has_type_filters_and_bulk_review_actions(self):
        report_admin = admin.site._registry[Report]

        self.assertIn("content_type", report_admin.list_filter)
        self.assertIn("status", report_admin.list_filter)
        self.assertIn("mark_reviewed", report_admin.actions)
        self.assertIn("dismiss_selected", report_admin.actions)

    def test_staff_can_remove_and_ban_author_from_publishing(self):
        self.report_post(self.readers[0])
        report = Report.objects.get()
        self.client.force_login(self.staff)
        response = self.client.post(
            reverse("moderation_action", args=[report.pk]),
            {"action": "remove", "removal_reason": "Confirmed spam"},
        )

        self.assertRedirects(response, reverse("moderation_queue"))
        self.post.refresh_from_db()
        self.assertEqual(self.post.status, Post.Status.REMOVED)
        self.assertEqual(self.post.removed_reason, "Confirmed spam")

        response = self.client.post(
            reverse("moderation_action", args=[report.pk]),
            {"action": "ban"},
        )
        self.assertRedirects(response, reverse("moderation_queue"))
        self.assertTrue(Profile.objects.get(user=self.author).banned_from_publishing)

        self.client.force_login(self.author)
        submit_url = reverse("submit_post")
        blocked = self.client.post(
            submit_url,
            {
                "title": "Blocked publication",
                "post_type": Post.PostType.ARTICLE,
                "body": "A valid long body. " * 8,
                "action": "publish",
            },
        )
        self.assertRedirects(blocked, reverse("my_posts"))
        self.assertFalse(Post.objects.filter(title="Blocked publication").exists())
